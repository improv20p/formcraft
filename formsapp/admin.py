from django.contrib import admin
from .models import Form, Field, Submission, SubmissionValue, Visit, AuditLog, Webhook

class FieldInline(admin.TabularInline):
    model = Field
    extra = 0

@admin.register(Form)
class FormAdmin(admin.ModelAdmin):
    list_display = ('name','slug','is_published','created_by','created_at')
    inlines = [FieldInline]

@admin.register(Submission)
class SubmissionAdmin(admin.ModelAdmin):
    list_display = ('id','form','unique_code','created_at')

admin.site.register(SubmissionValue)
admin.site.register(Visit)
admin.site.register(AuditLog)
admin.site.register(Webhook)
