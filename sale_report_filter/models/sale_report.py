from odoo import api, fields, models
from odoo.exceptions import UserError


class SaleReport(models.Model):
    _inherit = "sale.report"

    seller_id = fields.Many2one("res.partner", string="Vendor", readonly=True)

    def _select_additional_fields(self):
        res = super()._select_additional_fields()
        res["seller_id"] = "psi.partner_id"
        return res

    def _available_additional_pos_fields(self):
        res = super()._available_additional_pos_fields()
        res["seller_id"] = "psi.partner_id"
        return res

    def _get_vendor_lateral_join(self, order_alias):
        return f"""
            LEFT JOIN LATERAL (
                SELECT partner_id
                FROM product_supplierinfo
                WHERE product_tmpl_id = t.id
                  AND (product_id = p.id OR product_id IS NULL)
                  AND (company_id = {order_alias}.company_id OR company_id IS NULL)
                ORDER BY
                    CASE WHEN product_id = p.id THEN 0 ELSE 1 END,
                    sequence ASC,
                    id ASC
                LIMIT 1
            ) psi ON TRUE
        """

    def _from_sale(self):
        from_str = super()._from_sale()
        from_str += self._get_vendor_lateral_join("s")
        return from_str

    def _group_by_sale(self):
        group_by_str = super()._group_by_sale()
        group_by_str += ", psi.partner_id"
        return group_by_str

    def _from_pos(self):
        from_str = super()._from_pos()
        from_str += self._get_vendor_lateral_join("pos")
        return from_str

    def _group_by_pos(self):
        group_by_str = super()._group_by_pos()
        group_by_str += ", psi.partner_id"
        return group_by_str

    def _check_report_date_filter(self, domain, raise_warning=True):
        if not self.env.context.get("sale_report_require_date"):
            return
        has_date = any(
            isinstance(leaf, list | tuple) and len(leaf) == 3 and leaf[0] == "date"
            for leaf in (domain or [])
        )
        if not has_date:
            if raise_warning:
                raise UserError(
                    self.env._(
                        "Loading this report without a date filter can cause a high "
                        "server load. Please filter the data by date, ideally within "
                        "the last year or two."
                    )
                )
            return False
        return True

    @api.model
    def read_group(self, domain, *args, **kwargs):
        if not self._check_report_date_filter(domain, raise_warning=False):
            return []
        return super().read_group(domain, *args, **kwargs)

    @api.model
    def web_search_read(self, domain, *args, **kwargs):
        self._check_report_date_filter(domain)
        return super().web_search_read(domain, *args, **kwargs)

    @api.model
    @api.readonly
    def web_read_group(
        self, domain, fields, groupby, limit=None, offset=0, orderby=False, lazy=True
    ):
        self._check_report_date_filter(domain)
        return super().web_read_group(
            domain,
            fields,
            groupby,
            limit=limit,
            offset=offset,
            orderby=orderby,
            lazy=lazy,
        )
