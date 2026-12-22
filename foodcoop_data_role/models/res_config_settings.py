from odoo import api, models
from odoo.exceptions import AccessError

FOODCOOP_ADMIN_SETTINGS_APPS = {"coop_membership"}


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    def _is_foodcoop_admin_without_base_admin(self):
        return not self.env.user.has_group(
            "base.group_system"
        ) and self.env.user.has_group("foodcoop_data_role.group_Foodcoop_Admin")

    def _get_view(self, view_id=None, view_type="form", **options):
        if view_type == "form" and self._is_foodcoop_admin_without_base_admin():
            arch, view = super(ResConfigSettings, self.sudo())._get_view(
                view_id=view_id, view_type=view_type, **options
            )
            for app in arch.xpath("//app"):
                if app.get("name") not in FOODCOOP_ADMIN_SETTINGS_APPS:
                    app.getparent().remove(app)
            return arch, view
        return super()._get_view(view_id=view_id, view_type=view_type, **options)

    def _get_allowed_settings_fields(self):
        # Field names visible in the Foodcoop Admin filtered arch
        arch, _ = self.sudo()._get_view(view_type="form")
        return set(arch.xpath("//field/@name"))

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if self._is_foodcoop_admin_without_base_admin():
            allowed = self._get_allowed_settings_fields()
            tmp = self.sudo().new({})
            # Populate related company fields that are in the allowed view, in
            # the format of create(): x2many values must be commands, the web
            # client's onchange() iterates over them.
            res.update(
                {
                    n: f.convert_to_write(tmp[n], tmp)
                    for n in fields_list
                    if n not in res
                    and (f := self._fields.get(n))
                    and f.related
                    and n in allowed
                }
            )
            # Strip non-allowed related fields: ORM's _add_missing_default_values
            # calls default_get() for every field absent from create() vals, so if we
            # return e.g. account_price_include here, the ORM inverse writes it to
            # res.company and triggers @api.constrains('account_price_include').
            for n in list(res):
                f = self._fields.get(n)
                if f and f.related and n not in allowed:
                    del res[n]
            # Never return the hidden settings (secret keys...) to the user. The
            # ORM calls default_get() as sudo in create(), where hidden settings
            # must keep their current value so that execute() leaves them as is.
            if not self.env.su:
                res = {n: v for n, v in res.items() if n in allowed}
        return res

    def _read_format(self, fnames, load="_classic_read"):
        result = super()._read_format(fnames, load=load)
        if not self.env.su and self._is_foodcoop_admin_without_base_admin():
            # The settings record holds the current value of every setting
            allowed = self._get_allowed_settings_fields() | {"id"}
            result = [
                {n: v for n, v in vals.items() if n in allowed} for vals in result
            ]
        return result

    def _filter_settings_vals(self, vals):
        """Keep only the settings shown to Foodcoop Admin.

        Every other key is dropped, whatever its type: related fields write
        through to the company, and group_*, module_*, default_* and
        config_parameter fields are applied by execute(), which runs as sudo.
        Missing keys take their current value from default_get(), so execute()
        leaves them unchanged.
        """
        allowed = self._get_allowed_settings_fields()
        return {
            key: value
            for key, value in vals.items()
            if key in allowed and not key.startswith(("module_", "group_"))
        }

    def _get_sensitive_settings_fields(self):
        """Fields that execute() applies with sudo, other than through set_values()"""
        return [
            name
            for name, field in self._fields.items()
            if name.startswith(("default_", "group_", "module_"))
            or getattr(field, "config_parameter", False)
        ]

    def _check_sensitive_settings_unchanged(self):
        """Refuse to execute settings whose hidden values differ from the current ones.

        Defense in depth: create() and write() already drop them.
        """
        allowed = self._get_allowed_settings_fields()
        names = [
            name
            for name in self._get_sensitive_settings_fields()
            if name not in allowed or name.startswith(("module_", "group_"))
        ]
        current = self.sudo().new(self.sudo().default_get(names))
        for settings in self.sudo():
            changed = [
                name
                for name in names
                if self._fields[name].convert_to_write(settings[name], settings)
                != self._fields[name].convert_to_write(current[name], current)
            ]
            if changed:
                raise AccessError(
                    self.env._(
                        "You are not allowed to change these settings: %(fields)s",
                        fields=", ".join(changed),
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        if self._is_foodcoop_admin_without_base_admin():
            vals_list = [self._filter_settings_vals(vals) for vals in vals_list]
            # Return the records without sudo: the web client reads them right away
            return super(ResConfigSettings, self.sudo()).create(vals_list).sudo(False)
        return super().create(vals_list)

    def write(self, vals):
        if self._is_foodcoop_admin_without_base_admin():
            vals = self._filter_settings_vals(vals)
        return super().write(vals)

    def execute(self):
        if self._is_foodcoop_admin_without_base_admin():
            self._check_sensitive_settings_unchanged()
            return super(ResConfigSettings, self.sudo()).execute()
        return super().execute()
