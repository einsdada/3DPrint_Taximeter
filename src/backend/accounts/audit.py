from .models import AuditEvent


def record_audit(request, action, target, changes=None):
    user = getattr(request, "user", None)
    actor = user if user and user.is_authenticated else None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip_address = (forwarded.split(",", 1)[0].strip() if forwarded else request.META.get("REMOTE_ADDR")) or None
    return AuditEvent.objects.create(
        actor=actor,
        actor_label=actor.get_username() if actor else "系统 / 访客",
        action=action,
        target_model=target._meta.label_lower,
        target_id=str(target.pk or ""),
        target_label=str(target),
        changes=changes or {},
        ip_address=ip_address,
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:500],
    )


class AuditModelAdminMixin:
    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        record_audit(
            request,
            f"修改{obj._meta.verbose_name}" if change else f"创建{obj._meta.verbose_name}",
            obj,
            {"fields": list(form.changed_data)},
        )
