"""系统中可由超级管理员分配给职能组的业务权限。"""

BUSINESS_PERMISSIONS = (
    ("use_calculator", "使用客户计价器"),
    ("view_quote", "查看最终报价"),
    ("create_order", "创建订单"),
    ("view_order", "查看订单"),
    ("change_order", "修改订单基本信息"),
    ("change_order_quote", "修改订单报价"),
    ("confirm_order", "确认订单"),
    ("cancel_order", "取消订单"),
    ("start_printing", "开始打印"),
    ("complete_order", "完成订单"),
    ("trash_order", "移入订单回收站"),
    ("restore_order", "恢复回收站订单"),
    ("view_order_attachment", "查看订单附件"),
    ("download_order_attachment", "下载订单附件"),
    ("upload_order_attachment", "上传订单附件"),
    ("view_material", "查看材质"),
    ("add_material", "新增材质"),
    ("change_material", "修改材质"),
    ("deactivate_material", "停用材质"),
    ("view_inventory", "查看库存"),
    ("adjust_inventory", "调整库存数量"),
    ("manage_material_color", "管理耗材颜色"),
    ("change_stock_threshold", "修改库存预警值"),
    ("reorder_material", "调整耗材显示顺序"),
    ("view_pricing_rule", "查看计价规则"),
    ("add_pricing_rule", "新增计价规则"),
    ("change_pricing_rule", "修改计价规则"),
    ("toggle_pricing_rule", "启用或停用计价规则"),
    ("view_material_cost", "查看材料成本"),
    ("view_actual_cost", "查看实际打印成本"),
    ("view_order_profit", "查看订单利润"),
    ("view_calculation_detail", "查看完整计价过程"),
    ("view_financial_reports", "查看经营统计"),
    ("export_financial_data", "导出经营数据"),
    ("view_business_audit", "查看业务操作记录"),
)

BUSINESS_PERMISSION_CODES = frozenset(code for code, _ in BUSINESS_PERMISSIONS)


def permission_name(codename):
    return f"accounts.{codename}"


def has_business_perm(user, codename):
    """超级管理员拥有全部业务权限，其他用户只从职能组继承。"""
    if not user or not user.is_authenticated or not user.is_active:
        return False
    return user.is_superuser or user.has_perm(permission_name(codename))
