from django import forms
from django.contrib.auth.forms import UserChangeForm, UserCreationForm
from django.contrib.auth.models import Group, Permission

from .models import User
from .permissions import BUSINESS_PERMISSION_CODES


class StaffUserCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = (
            "username", "email", "display_name", "phone", "account_type", "is_staff",
            "is_active", "must_change_password", "groups",
        )

    def clean_groups(self):
        groups = self.cleaned_data.get("groups")
        if self.cleaned_data.get("account_type") == User.AccountType.CUSTOMER and groups:
            raise forms.ValidationError("客户账号不能加入内部职能组。")
        return groups


class StaffUserChangeForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = User
        fields = "__all__"

    def clean_groups(self):
        groups = self.cleaned_data.get("groups")
        if self.cleaned_data.get("account_type") == User.AccountType.CUSTOMER and groups:
            raise forms.ValidationError("客户账号不能加入内部职能组。")
        return groups


class BusinessGroupForm(forms.ModelForm):
    permissions = forms.ModelMultipleChoiceField(
        label="业务权限",
        required=False,
        queryset=Permission.objects.none(),
        widget=forms.CheckboxSelectMultiple,
        help_text="员工通过所属职能组获得权限；一个员工可加入多个组。",
    )

    class Meta:
        model = Group
        fields = ("name", "permissions")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["permissions"].queryset = Permission.objects.filter(
            content_type__app_label="accounts",
            codename__in=BUSINESS_PERMISSION_CODES,
        ).order_by("name")
