from django.db import models
from django.contrib.auth.models import User

class FieldType(models.TextChoices):
    UNIQUE_ID = 'UNIQUE_ID', 'Unique ID'
    DATETIME  = 'DATETIME', 'Date & Time'
    SHORT_TEXT = 'SHORT_TEXT', 'Short Text'
    LONG_TEXT  = 'LONG_TEXT', 'Long Text'
    LATITUDE   = 'LATITUDE', 'Latitude'
    LONGITUDE  = 'LONGITUDE', 'Longitude'
    CONTACT    = 'CONTACT', 'Contact (JSON)'

class Form(models.Model):
    id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    is_published = models.BooleanField(default=False)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='owned_forms')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.name

class Field(models.Model):
    id = models.BigAutoField(primary_key=True)
    form = models.ForeignKey(Form, on_delete=models.CASCADE, related_name='fields')
    label = models.CharField(max_length=200)
    type = models.CharField(max_length=20, choices=FieldType.choices)
    required = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=0)
    config = models.JSONField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order']

class Submission(models.Model):
    id = models.BigAutoField(primary_key=True)
    form = models.ForeignKey(Form, on_delete=models.CASCADE, related_name='submissions')
    unique_code = models.CharField(max_length=32, blank=True, null=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

class SubmissionValue(models.Model):
    id = models.BigAutoField(primary_key=True)
    submission = models.ForeignKey(Submission, on_delete=models.CASCADE, related_name='values')
    field = models.ForeignKey(Field, on_delete=models.CASCADE, related_name='values')
    value_text = models.TextField(blank=True, null=True)
    value_number = models.FloatField(blank=True, null=True)
    value_date = models.DateTimeField(blank=True, null=True)
    value_json = models.JSONField(blank=True, null=True)

class Visit(models.Model):
    id = models.BigAutoField(primary_key=True)
    path = models.CharField(max_length=500)
    referrer = models.CharField(max_length=500, blank=True, null=True)
    user_agent = models.TextField(blank=True, null=True)
    ip = models.CharField(max_length=100, blank=True, null=True)
    country = models.CharField(max_length=100, blank=True, null=True)
    city = models.CharField(max_length=100, blank=True, null=True)
    lat = models.FloatField(blank=True, null=True)
    lng = models.FloatField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

class AuditLog(models.Model):
    id = models.BigAutoField(primary_key=True)
    actor = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=100)
    entity = models.CharField(max_length=100)
    entity_id = models.CharField(max_length=100, blank=True, null=True)
    meta = models.JSONField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

class Webhook(models.Model):
    EVENT_CHOICES = (
        ('SUBMISSION_CREATED','SUBMISSION_CREATED'),
        ('SUBMISSION_UPDATED','SUBMISSION_UPDATED'),
        ('SUBMISSION_DELETED','SUBMISSION_DELETED'),
    )
    id = models.BigAutoField(primary_key=True)
    form = models.ForeignKey(Form, on_delete=models.CASCADE, related_name='webhooks')
    url = models.URLField()
    secret = models.CharField(max_length=200, blank=True, null=True)
    event = models.CharField(max_length=50, choices=EVENT_CHOICES, default='SUBMISSION_CREATED')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Webhook({self.form.slug} → {self.event})"
