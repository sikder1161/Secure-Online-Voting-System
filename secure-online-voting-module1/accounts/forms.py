
import re
from uuid import uuid4

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.db import transaction
from django.utils import timezone

from .models import User, VoterProfile


def validate_date_of_birth(value):
    """Validate birth date without blocking under-18 registration."""

    today = timezone.localdate()

    if value > today:
        raise forms.ValidationError(
            "Date of birth cannot be in the future."
        )

    if value.year < today.year - 120:
        raise forms.ValidationError(
            "Please enter a valid date of birth."
        )

    return value


# =====================================
# Q2 - VOTER REGISTRATION WITH NID
# =====================================

class VoterRegistrationForm(UserCreationForm):

    first_name = forms.CharField(max_length=150)

    last_name = forms.CharField(max_length=150)

    email = forms.EmailField()

    department = forms.CharField(
        max_length=100,
        required=False
    )

    date_of_birth = forms.DateField(
        label="Date of birth",
        widget=forms.DateInput(
            attrs={
                "type": "date",
                "class": "form-control"
            }
        ),
        help_text="You must be at least 18 years old to vote."
    )

    nid_number = forms.CharField(
        required=True,
        min_length=10,
        max_length=17,
        label="National ID Number",
        help_text="Enter your 10, 13, or 17-digit NID.",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Enter National ID Number",
                "inputmode": "numeric",
                "autocomplete": "off"
            }
        )
    )

    class Meta(UserCreationForm.Meta):
        model = User

        fields = (
            "username",
            "first_name",
            "last_name",
            "email",
            "department",
            "date_of_birth",
            "nid_number",
            "password1",
            "password2",
        )

    def clean_date_of_birth(self):
        return validate_date_of_birth(
            self.cleaned_data["date_of_birth"]
        )

    def clean_email(self):

        email = self.cleaned_data["email"].strip().lower()

        if User.objects.filter(
            email__iexact=email
        ).exists():

            raise forms.ValidationError(
                "This email is already registered."
            )

        return email

    def clean_nid_number(self):

        nid = self.cleaned_data["nid_number"].strip()

        if not re.fullmatch(
            r"(?:[0-9]{10}|[0-9]{13}|[0-9]{17})",
            nid
        ):
            raise forms.ValidationError(
                "NID must contain exactly 10, 13, or 17 digits."
            )

        if VoterProfile.objects.filter(
            nid_number=nid
        ).exists():

            raise forms.ValidationError(
                "This NID number is already registered."
            )

        return nid

    @transaction.atomic
    def save(self, commit=True):

        if not commit:
            raise ValueError(
                "Registration requires commit=True"
            )

        user = super().save(commit=False)

        # Public users can only register as voters.
        user.role = User.Role.VOTER

        user.email = self.cleaned_data["email"]
        user.first_name = self.cleaned_data["first_name"]
        user.last_name = self.cleaned_data["last_name"]

        user.save()

        # Preserve existing database requirements without
        # asking the user for an institutional ID.
        internal_id = "AUTO-" + uuid4().hex[:20].upper()

        VoterProfile.objects.create(
            user=user,
            institutional_id=internal_id,
            department=self.cleaned_data["department"],
            date_of_birth=self.cleaned_data["date_of_birth"],
            nid_number=self.cleaned_data["nid_number"],
        )

        return user


# =====================================
# EXISTING VOTER PROFILE EDIT FORM
# =====================================

class VoterProfileEditForm(forms.Form):

    first_name = forms.CharField(
        max_length=150,
        label="First name"
    )

    last_name = forms.CharField(
        max_length=150,
        label="Last name"
    )

    department = forms.CharField(
        max_length=100,
        required=False,
        label="Department"
    )

    date_of_birth = forms.DateField(
        label="Date of birth",
        widget=forms.DateInput(
            attrs={"type": "date"}
        ),
        help_text=(
            "Date of birth is required. "
            "Changing it requires another approval."
        )
    )

    def clean_date_of_birth(self):
        return validate_date_of_birth(
            self.cleaned_data["date_of_birth"]
        )

    def clean_first_name(self):
        return self.cleaned_data["first_name"].strip()

    def clean_last_name(self):
        return self.cleaned_data["last_name"].strip()

    def clean_department(self):
        return self.cleaned_data["department"].strip()


# =====================================
# Q2 - NID DOCUMENT UPLOAD FORM
# =====================================

class NIDUploadForm(forms.ModelForm):

    class Meta:
        model = VoterProfile

        fields = ["nid_document"]

        widgets = {
            "nid_document": forms.ClearableFileInput(
                attrs={
                    "class": "form-control",
                    "accept": ".jpg,.jpeg,.png,.pdf"
                }
            )
        }

    def clean_nid_document(self):

        file = self.cleaned_data.get("nid_document")

        if not file:
            raise forms.ValidationError(
                "Please upload your NID document."
            )

        if file.size > 2 * 1024 * 1024:
            raise forms.ValidationError(
                "Maximum document size is 2 MB."
            )

        if not file.name.lower().endswith(
            (".jpg", ".jpeg", ".png", ".pdf")
        ):
            raise forms.ValidationError(
                "Only JPG, PNG or PDF documents are allowed."
            )

        return file
