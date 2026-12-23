from taximeter.models import Material, MaterialColorInventory


class ManagedMaterial(Material):
    class Meta:
        proxy = True
        verbose_name = "材质管理"
        verbose_name_plural = "材质管理"


class ManagedColorInventory(MaterialColorInventory):
    class Meta:
        proxy = True
        verbose_name = "颜色管理"
        verbose_name_plural = "颜色管理"


class MaterialOverview(Material):
    class Meta:
        proxy = True
        verbose_name = "耗材总览"
        verbose_name_plural = "耗材总览"
