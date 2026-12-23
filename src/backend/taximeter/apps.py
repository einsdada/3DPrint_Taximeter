from django.apps import AppConfig


class TaximeterConfig(AppConfig):
    name = 'taximeter'
    verbose_name = '计价与订单管理'

    def ready(self):
        from types import MethodType
        from django.contrib import admin

        if getattr(admin.site, "_print3d_ordered_apps", False):
            return
        original_get_app_list = admin.site.get_app_list
        order = {"calculator": 0, "material_management": 1, "pricing_rules": 2, "order_management": 3}
        model_order = {
            "material_management": {
                "materialoverview": 0,
                "managedmaterial": 1,
                "managedcolorinventory": 2,
            },
            "order_management": {
                "orderoverview": 0,
                "orderanalytics": 1,
                "managedorder": 2,
                "managedattachment": 3,
                "recycledorder": 4,
            },
        }

        def get_ordered_app_list(site, request, app_label=None):
            app_list = original_get_app_list(request, app_label)
            for app in app_list:
                current_model_order = model_order.get(app["app_label"], {})
                app["models"] = sorted(
                    app["models"],
                    key=lambda model: (
                        current_model_order.get(model["object_name"].lower(), 99),
                        model["name"],
                    ),
                )
            return sorted(app_list, key=lambda app: (order.get(app["app_label"], 99), app["name"]))

        admin.site.get_app_list = MethodType(get_ordered_app_list, admin.site)
        admin.site._print3d_ordered_apps = True
