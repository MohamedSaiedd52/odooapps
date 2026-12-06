# -*- coding: utf-8 -*-
import unicodedata

from odoo import api, fields, models, _
from odoo.exceptions import UserError

MAX_RESULTS = 80
NUMERIC_TYPES = ('integer', 'float', 'monetary')
RELATIONAL_TYPES = ('many2one', 'one2many', 'many2many')
SKIPPED_TYPES = ('binary', 'image', 'json', 'properties', 'properties_definition', 'reference', 'many2one_reference')


def _normalize(text):
    """Make Arabic spellings comparable: الخلطه == الخلطة, أ == ا, ى == ي."""
    text = unicodedata.normalize('NFKD', text or '')
    text = ''.join(c for c in text if not unicodedata.combining(c))
    for src, dst in (('ـ', ''), ('ٱ', 'ا'), ('ة', 'ه'), ('ى', 'ي'), ('ؤ', 'و'), ('ئ', 'ي')):
        text = text.replace(src, dst)
    return ' '.join(text.lower().split())


class SearchHelperWizard(models.TransientModel):
    _name = 'search.helper.wizard'
    _description = 'Search Helper'

    model_id = fields.Many2one(
        'ir.model', string='Screen (Model)', required=True, ondelete='cascade',
        domain=[('transient', '=', False)])
    term = fields.Char(string='What are you looking for?')
    line_ids = fields.One2many('search.helper.line', 'wizard_id', string='Results')
    searched = fields.Boolean()

    @api.depends('model_id', 'term')
    def _compute_display_name(self):
        for wizard in self:
            wizard.display_name = _('Search Helper')

    def _candidate_fields(self):
        """Yield (path, label, description, parent label) for the model fields and the
        fields one relation away (lines, linked records)."""
        self.ensure_one()
        attributes = ['string', 'type', 'relation', 'searchable']
        model_fields = self.env[self.model_id.model].fields_get(attributes=attributes)
        for name, desc in model_fields.items():
            if desc.get('searchable') and desc['type'] not in SKIPPED_TYPES:
                yield name, desc['string'], desc, None
        comodel_fields = {}
        for name, desc in model_fields.items():
            comodel = desc.get('relation')
            if not desc.get('searchable') or desc['type'] not in RELATIONAL_TYPES or comodel not in self.env:
                continue
            if comodel not in comodel_fields:
                comodel_fields[comodel] = self.env[comodel].fields_get(attributes=attributes)
            for sub_name, sub_desc in comodel_fields[comodel].items():
                if sub_desc.get('searchable') and sub_desc['type'] not in SKIPPED_TYPES:
                    yield '%s.%s' % (name, sub_name), sub_desc['string'], sub_desc, desc['string']

    def action_search(self):
        self.ensure_one()
        tokens = _normalize(self.term).split()
        if not tokens:
            raise UserError(_('Type what you are looking for first.'))
        matches = []
        for path, label, desc, parent_label in self._candidate_fields():
            own = _normalize('%s %s' % (label, path.split('.')[-1]))
            full = _normalize('%s %s %s' % (parent_label or '', label, path))
            if not all(token in full for token in tokens) or not any(token in own for token in tokens):
                continue
            exact = _normalize(label) == ' '.join(tokens)
            matches.append((bool(parent_label), not exact, len(label), path, label, desc, parent_label))
        matches.sort(key=lambda m: m[:4])
        commands = [fields.Command.clear()]
        for sequence, (_nested, _inexact, _len, path, label, desc, parent_label) in enumerate(matches[:MAX_RESULTS]):
            numeric = desc['type'] in NUMERIC_TYPES
            commands.append(fields.Command.create({
                'sequence': sequence,
                'path': path,
                'label': '%s ← %s' % (parent_label, label) if parent_label else label,
                'ttype': desc['type'],
                'operator': '>' if numeric else 'set',
                'value': '0' if numeric else False,
            }))
        self.write({'line_ids': commands, 'searched': True})
        return True


class SearchHelperLine(models.TransientModel):
    _name = 'search.helper.line'
    _description = 'Search Helper Result'
    _order = 'sequence, id'

    wizard_id = fields.Many2one('search.helper.wizard', required=True, ondelete='cascade')
    sequence = fields.Integer()
    label = fields.Char(string='Field', readonly=True)
    path = fields.Char(string='Technical Path', readonly=True)
    ttype = fields.Char(string='Type', readonly=True)
    operator = fields.Selection([
        ('set', 'is set'),
        ('not_set', 'is not set'),
        ('=', 'equals'),
        ('!=', 'does not equal'),
        ('>', 'greater than'),
        ('>=', 'greater than or equal to'),
        ('<', 'less than'),
        ('<=', 'less than or equal to'),
        ('ilike', 'contains'),
        ('not ilike', 'does not contain'),
    ], string='Condition', required=True, default='set')
    value = fields.Char(string='Value')
    domain = fields.Char(string='Filter (Domain)', compute='_compute_domain')
    instructions = fields.Text(string='Instructions', compute='_compute_domain')

    def _get_value(self):
        self.ensure_one()
        value = (self.value or '').strip()
        if self.ttype in NUMERIC_TYPES:
            try:
                number = float(value or 0)
            except ValueError:
                raise UserError(_('The field "%s" is numeric, enter a number as value.', self.label))
            return int(number) if self.ttype == 'integer' else number
        if self.ttype == 'boolean':
            return value.lower() in ('1', 'true', 'yes', 'y', 'نعم', 'صح')
        return value

    def _get_domain(self):
        self.ensure_one()
        if self.operator == 'set':
            return [(self.path, '!=', False)]
        if self.operator == 'not_set':
            return [(self.path, '=', False)]
        return [(self.path, self.operator, self._get_value())]

    @api.depends('path', 'ttype', 'operator', 'value', 'label')
    def _compute_domain(self):
        operators = dict(self._fields['operator']._description_selection(self.env))
        for line in self:
            if not line.path:
                line.domain = line.instructions = False
                continue
            try:
                domain = line._get_domain()
            except UserError:
                line.domain = line.instructions = False
                continue
            line.domain = repr(domain)
            condition = operators.get(line.operator, '')
            if line.operator not in ('set', 'not_set'):
                condition = '%s %s' % (condition, domain[0][2])
            line.instructions = '\n'.join([
                _('1. Open the "%s" screen.', line.wizard_id.model_id.name),
                _('2. In the search bar click the ▾ arrow, then under "Filters" choose "Custom Filter...".'),
                _('3. In the field box choose: %s', line.label),
                _('4. Condition: %s', condition),
                _('5. Click "Search". You can then save it from "Favorites".'),
                _('Or, in developer mode (debug=1), paste this line in the code editor at the bottom of the custom filter dialog:'),
                line.domain,
            ])

    def action_open(self):
        """Open the records matching this filter."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': '%s: %s' % (self.wizard_id.model_id.name, self.label),
            'res_model': self.wizard_id.model_id.model,
            'view_mode': 'list,form',
            'views': [(False, 'list'), (False, 'form')],
            'domain': self._get_domain(),
            'target': 'current',
        }

    def action_show_instructions(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Search Instructions'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
        }

    def action_save_favorite(self):
        """Save the filter in the Favorites of every screen of the model,
        for the current user."""
        self.ensure_one()
        operators = dict(self._fields['operator']._description_selection(self.env))
        name = '%s: %s' % (self.label, operators[self.operator])
        if self.operator not in ('set', 'not_set'):
            name = '%s %s' % (name, self.value or '')
        self.env['ir.filters'].create_filter({
            'name': name,
            'model_id': self.wizard_id.model_id.model,
            'domain': repr(self._get_domain()),
            'user_ids': [fields.Command.set(self.env.user.ids)],
        })
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': _('Saved in "Favorites" as: %s', name),
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }
