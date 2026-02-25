from django.shortcuts import render, redirect
from django.shortcuts import get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import transaction, IntegrityError
from django.http import HttpResponse, HttpResponseForbidden
from django.contrib import messages
from datetime import datetime
import csv
import io
import json
from django.utils.text import slugify

from .models import Form, Field, FieldType, Submission, SubmissionValue, AuditLog
from .utils import nano, deliver_webhooks


def in_editor_group(user):
    return user.is_authenticated and (user.is_superuser or user.groups.filter(name__in=['ADMIN','EDITOR']).exists())

def in_admin_group(user):
    return user.is_authenticated and (user.is_superuser or user.groups.filter(name='ADMIN').exists())

# ---------- Slug utilities ----------

def generate_unique_slug(base: str, *, exclude_id=None, max_len: int = 200) -> str:
    """Slugify and ensure uniqueness by adding -2, -3, ... if needed."""
    seed = slugify(base) or "form"
    seed = seed[:max_len]
    candidate = seed
    i = 2
    qs = Form.objects.all()
    if exclude_id:
        qs = qs.exclude(id=exclude_id)
    while qs.filter(slug=candidate).exists():
        suffix = f"-{i}"
        trim = max_len - len(suffix)
        candidate = f"{seed[:trim]}{suffix}"
        i += 1
    return candidate

# ---------- Site & Fallback ----------

def site_home(request):
    return render(request, 'under_dev.html', {'title': 'Home', 'note': 'Welcome to FormCraft – Home (Under Development).'})

def under_development(request, rest=None):
    return render(request, 'under_dev.html', {'title': 'Under Development', 'note': 'Under Development'})

# ---------- Public ----------

def _not_published_page(request, form):
    note = (
        "This form is not published yet. If you are the owner, go to Admin → Forms → Edit, and tick “Published”, then save."
        if in_editor_group(request.user) else
        "The form owner hasn't published this form yet. Please check back later."
    )
    return render(request, 'public/not_published.html', {'form_obj': form, 'note': note})


def form_render(request, slug):
    # Do not 404 on unknown slugs; show Under Development instead
    form = Form.objects.filter(slug=slug).first()
    if not form:
        return under_development(request, rest=f'forms/{slug}/')

    # If not published, never display the form; show guidance
    if not form.is_published:
        return _not_published_page(request, form)

    if request.method == 'POST':
        values_map = {}
        for f in form.fields.all():
            key = f"field_{f.id}"
            if f.type == FieldType.CONTACT:
                values_map[f.id] = {
                    'name': request.POST.get(key + '_name') or '',
                    'email': request.POST.get(key + '_email') or '',
                    'phone': request.POST.get(key + '_phone') or '',
                }
            elif f.type in [FieldType.LATITUDE, FieldType.LONGITUDE]:
                raw = request.POST.get(key)
                values_map[f.id] = float(raw) if raw not in (None, '') else None
            elif f.type == FieldType.DATETIME:
                raw = request.POST.get(key)
                values_map[f.id] = datetime.fromisoformat(raw) if raw else None
            elif f.type in [FieldType.SHORT_TEXT, FieldType.LONG_TEXT]:
                values_map[f.id] = request.POST.get(key) or ''
            elif f.type == FieldType.UNIQUE_ID:
                values_map[f.id] = None

        # Required validation
        for f in form.fields.all():
            if not f.required: continue
            v = values_map.get(f.id)
            if f.type == FieldType.CONTACT:
                if not (v and (v.get('name') or v.get('email') or v.get('phone'))):
                    messages.error(request, f"'{f.label}' is required.")
                    return render(request, 'public/form_render.html', {'form_obj': form})
            elif f.type in [FieldType.SHORT_TEXT, FieldType.LONG_TEXT]:
                if not v:
                    messages.error(request, f"'{f.label}' is required.")
                    return render(request, 'public/form_render.html', {'form_obj': form})
            else:
                if v is None or v == '':
                    messages.error(request, f"'{f.label}' is required.")
                    return render(request, 'public/form_render.html', {'form_obj': form})

        with transaction.atomic():
            submission = Submission.objects.create(form=form)
            for f in form.fields.all():
                v = values_map.get(f.id)
                if f.type == FieldType.UNIQUE_ID:
                    code = nano(8)
                    SubmissionValue.objects.create(submission=submission, field=f, value_text=code)
                    submission.unique_code = code
                    submission.save(update_fields=['unique_code'])
                elif f.type == FieldType.DATETIME:
                    if v: SubmissionValue.objects.create(submission=submission, field=f, value_date=v)
                elif f.type in [FieldType.SHORT_TEXT, FieldType.LONG_TEXT]:
                    if v is not None: SubmissionValue.objects.create(submission=submission, field=f, value_text=v)
                elif f.type in [FieldType.LATITUDE, FieldType.LONGITUDE]:
                    if v is not None: SubmissionValue.objects.create(submission=submission, field=f, value_number=v)
                elif f.type == FieldType.CONTACT:
                    if v: SubmissionValue.objects.create(submission=submission, field=f, value_json=v)

            AuditLog.objects.create(actor=request.user if request.user.is_authenticated else None,
                                    action='SUBMISSION_CREATE', entity='Submission', entity_id=str(submission.id),
                                    meta={'form': form.slug})

        payload = serialize_submission(submission)
        deliver_webhooks(form, 'SUBMISSION_CREATED', payload)
        return redirect('form_thanks', slug=slug)

    return render(request, 'public/form_render.html', {'form_obj': form})


def form_thanks(request, slug):
    form = Form.objects.filter(slug=slug).first()
    if not form:
        return under_development(request, rest=f'forms/{slug}/thanks/')
    if not form.is_published:
        return _not_published_page(request, form)
    return render(request, 'public/form_render.html', {'form_obj': None, 'thanks': True})

# Helper to serialize a submission

def serialize_submission(sub):
    form = sub.form
    data = {
        'submission_id': sub.id,
        'form_id': form.id,
        'form_slug': form.slug,
        'unique_code': sub.unique_code,
        'created_at': sub.created_at.isoformat(),
        'updated_at': sub.updated_at.isoformat(),
        'values': {}
    }
    for v in sub.values.select_related('field'):
        f = v.field
        if f.type in [FieldType.SHORT_TEXT, FieldType.LONG_TEXT, FieldType.UNIQUE_ID]:
            data['values'][f.label] = v.value_text
        elif f.type in [FieldType.LATITUDE, FieldType.LONGITUDE]:
            data['values'][f.label] = v.value_number
        elif f.type == FieldType.DATETIME:
            data['values'][f.label] = v.value_date.isoformat() if v.value_date else None
        elif f.type == FieldType.CONTACT:
            data['values'][f.label] = v.value_json
    return data

# ---------- Admin ----------

@login_required
@user_passes_test(in_editor_group)
def admin_forms_list(request):
    forms = Form.objects.all()
    return render(request, 'admin/forms_list.html', {'forms': forms})

@login_required
@user_passes_test(in_editor_group)
def admin_form_new(request):
    if request.method == 'POST':
        name = (request.POST.get('name') or '').strip()
        posted_slug = (request.POST.get('slug') or '').strip()
        description = request.POST.get('description') or ''
        is_published = bool(request.POST.get('is_published'))

        fields_json = request.POST.get('fields_json')
        if fields_json is None:
            messages.error(request, 'Fields data missing. Please try again.')
            return render(request, 'admin/form_edit.html', {'mode': 'new', 'form_obj': {'name':name,'slug':posted_slug,'description':description,'is_published':is_published}, 'fields': []})
        try:
            field_defs = json.loads(fields_json)
        except Exception:
            messages.error(request, 'Could not parse fields. Please save again.')
            return render(request, 'admin/form_edit.html', {'mode': 'new', 'form_obj': {'name':name,'slug':posted_slug,'description':description,'is_published':is_published}, 'fields': []})

        base_for_slug = posted_slug or name or 'form'
        safe_unique_slug = generate_unique_slug(base_for_slug)

        with transaction.atomic():
            try:
                form = Form.objects.create(name=name, slug=safe_unique_slug, description=description, is_published=is_published, created_by=request.user)
            except IntegrityError:
                # Rare race fallback: compute another and retry once
                safe_unique_slug = generate_unique_slug(base_for_slug)
                form = Form.objects.create(name=name, slug=safe_unique_slug, description=description, is_published=is_published, created_by=request.user)

            for idx, f in enumerate(field_defs or []):
                Field.objects.create(
                    form=form,
                    label=f.get('label') or f.get('type'),
                    type=f.get('type'),
                    required=bool(f.get('required')),
                    order=idx,
                    config=f.get('config') or {},
                )
            AuditLog.objects.create(actor=request.user, action='FORM_CREATE', entity='Form', entity_id=str(form.id))
        messages.success(request, f'Form created successfully. Slug set to “{form.slug}”.')
        return redirect('admin_forms_list')
    # ensure template gets a list for JS even on new
    return render(request, 'admin/form_edit.html', {'mode': 'new', 'fields': []})

@login_required
@user_passes_test(in_editor_group)
def admin_form_edit(request, form_id):
    form_obj = get_object_or_404(Form, id=form_id)
    if request.method == 'POST':
        name = (request.POST.get('name') or '').strip()
        posted_slug = (request.POST.get('slug') or '').strip()
        description = request.POST.get('description') or ''
        is_published = bool(request.POST.get('is_published'))

        fields_json = request.POST.get('fields_json')
        if fields_json is None:
            messages.error(request, 'Fields data missing. Please try again.')
            fields = list(form_obj.fields.order_by('order').values('id','label','type','required','order','config'))
            return render(request, 'admin/form_edit.html', {'mode': 'edit', 'form_obj': form_obj, 'fields': fields})
        try:
            field_defs = json.loads(fields_json)
        except Exception:
            messages.error(request, 'Could not parse fields. Please save again.')
            fields = list(form_obj.fields.order_by('order').values('id','label','type','required','order','config'))
            return render(request, 'admin/form_edit.html', {'mode': 'edit', 'form_obj': form_obj, 'fields': fields})

        with transaction.atomic():
            # Recompute slug if changed/blank
            if posted_slug and posted_slug != form_obj.slug:
                form_obj.slug = generate_unique_slug(posted_slug, exclude_id=form_obj.id)
            elif not posted_slug:
                form_obj.slug = generate_unique_slug(name or form_obj.name, exclude_id=form_obj.id)

            form_obj.name = name
            form_obj.description = description
            form_obj.is_published = is_published
            try:
                form_obj.save()
            except IntegrityError:
                form_obj.slug = generate_unique_slug(form_obj.slug, exclude_id=form_obj.id)
                form_obj.save()

            kept_ids = []
            for idx, fd in enumerate(field_defs or []):
                fid = fd.get('id')
                if fid:
                    f = form_obj.fields.get(id=fid)
                    f.label = fd.get('label') or f.label
                    f.type = fd.get('type') or f.type
                    f.required = bool(fd.get('required'))
                    f.order = idx
                    f.config = fd.get('config') or {}
                    f.save(); kept_ids.append(f.id)
                else:
                    f = form_obj.fields.create(label=fd.get('label') or fd.get('type'), type=fd.get('type'), required=bool(fd.get('required')), order=idx, config=fd.get('config') or {})
                    kept_ids.append(f.id)
            form_obj.fields.exclude(id__in=kept_ids).delete()
            AuditLog.objects.create(actor=request.user, action='FORM_UPDATE', entity='Form', entity_id=str(form_obj.id))
        messages.success(request, f'Form saved. Slug now “{form_obj.slug}”.')
        return redirect('admin_forms_list')

    # Pre-serialize fields for JS (safe JSON)
    fields = list(form_obj.fields.order_by('order').values('id','label','type','required','order','config'))
    return render(request, 'admin/form_edit.html', {'mode': 'edit', 'form_obj': form_obj, 'fields': fields})

@login_required
@user_passes_test(in_admin_group)
def admin_form_delete(request, form_id):
    form_obj = get_object_or_404(Form, id=form_id)
    if request.method == 'POST':
        AuditLog.objects.create(actor=request.user, action='FORM_DELETE', entity='Form', entity_id=str(form_obj.id))
        form_obj.delete()
        return redirect('admin_forms_list')
    return HttpResponseForbidden('POST required')

@login_required
@user_passes_test(in_editor_group)
def admin_submissions_list(request, form_id):
    form_obj = get_object_or_404(Form, id=form_id)
    submissions = form_obj.submissions.select_related('form').order_by('-created_at')
    return render(request, 'admin/submissions_list.html', {'form_obj': form_obj, 'submissions': submissions})

@login_required
@user_passes_test(in_editor_group)
def admin_submission_view(request, submission_id):
    sub = get_object_or_404(Submission, id=submission_id)
    form_obj = sub.form
    val_map = {v.field_id: v for v in sub.values.select_related('field')}
    if request.method == 'POST':
        with transaction.atomic():
            sub.values.all().delete()
            for f in form_obj.fields.all():
                key = f"field_{f.id}"
                if f.type == FieldType.CONTACT:
                    v = {
                        'name': request.POST.get(key + '_name') or '',
                        'email': request.POST.get(key + '_email') or '',
                        'phone': request.POST.get(key + '_phone') or '',
                    }
                    SubmissionValue.objects.create(submission=sub, field=f, value_json=v)
                elif f.type == FieldType.DATETIME:
                    raw = request.POST.get(key)
                    v = datetime.fromisoformat(raw) if raw else None
                    if v: SubmissionValue.objects.create(submission=sub, field=f, value_date=v)
                elif f.type in [FieldType.SHORT_TEXT, FieldType.LONG_TEXT]:
                    v = request.POST.get(key) or ''
                    SubmissionValue.objects.create(submission=sub, field=f, value_text=v)
                elif f.type in [FieldType.LATITUDE, FieldType.LONGITUDE]:
                    raw = request.POST.get(key)
                    v = float(raw) if raw not in (None, '') else None
                    if v is not None: SubmissionValue.objects.create(submission=sub, field=f, value_number=v)
                elif f.type == FieldType.UNIQUE_ID:
                    v = request.POST.get(key) or sub.unique_code or nano(8)
                    sub.unique_code = v; sub.save(update_fields=['unique_code'])
                    SubmissionValue.objects.create(submission=sub, field=f, value_text=v)
            AuditLog.objects.create(actor=request.user, action='SUBMISSION_UPDATE', entity='Submission', entity_id=str(sub.id))
        payload = serialize_submission(sub)
        deliver_webhooks(form_obj, 'SUBMISSION_UPDATED', payload)
        messages.success(request, 'Submission updated.')
        return redirect('admin_submission_view', submission_id=sub.id)
    return render(request, 'admin/submission_view.html', { 'submission': sub, 'form_obj': form_obj, 'val_map': val_map })

@login_required
@user_passes_test(in_editor_group)
def admin_submission_delete(request, submission_id):
    sub = get_object_or_404(Submission, id=submission_id)
    if request.method == 'POST':
        form_obj = sub.form
        payload = serialize_submission(sub)
        AuditLog.objects.create(actor=request.user, action='SUBMISSION_DELETE', entity='Submission', entity_id=str(sub.id))
        sub.delete()
        deliver_webhooks(form_obj, 'SUBMISSION_DELETED', payload)
        return redirect('admin_submissions_list', form_id=form_obj.id)
    return HttpResponseForbidden('POST required')

# --------- CSV Export ---------
@login_required
@user_passes_test(in_editor_group)
def admin_export_csv(request, form_id):
    form_obj = get_object_or_404(Form, id=form_id)
    subs = list(form_obj.submissions.order_by('id').prefetch_related('values__field'))
    fields = list(form_obj.fields.all())
    headers = ['submission_id','unique_code','created_at']
    expanded = []
    for f in fields:
        if f.type == FieldType.CONTACT:
            expanded.append((f, ['name','email','phone']))
            headers += [f.label + ' - name', f.label + ' - email', f.label + ' - phone']
        else:
            expanded.append((f, None))
            headers.append(f.label)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(headers)

    for s in subs:
        row = [s.id, s.unique_code or '', s.created_at.isoformat()]
        vmap = {v.field_id: v for v in s.values.all()}
        for f, subkeys in expanded:
            v = vmap.get(f.id)
            if f.type == FieldType.CONTACT:
                data = (v.value_json if v else {}) or {}
                row += [data.get('name',''), data.get('email',''), data.get('phone','')]
            elif f.type in [FieldType.SHORT_TEXT, FieldType.LONG_TEXT, FieldType.UNIQUE_ID]:
                row.append((v.value_text if v else '') or '')
            elif f.type in [FieldType.LATITUDE, FieldType.LONGITUDE]:
                row.append(v.value_number if (v and v.value_number is not None) else '')
            elif f.type == FieldType.DATETIME:
                row.append(v.value_date.isoformat() if (v and v.value_date) else '')
        writer.writerow(row)

    resp = HttpResponse(output.getvalue(), content_type='text/csv')
    resp['Content-Disposition'] = f'attachment; filename="{form_obj.slug}_submissions.csv"'
    return resp
