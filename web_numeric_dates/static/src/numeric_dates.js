/**
 * Odoo 19 displays date / datetime fields as "Nov 14" (month name, year hidden
 * for the current year) unless the field carries options="{'numeric': true}".
 * This file makes "numeric" the default, so the Date Format / Time Format set
 * on the user's language is used everywhere (time shown without seconds). A field can still opt out with
 * options="{'numeric': false}".
 */
import { localization } from "@web/core/l10n/localization";
import { registry } from "@web/core/registry";
import { exprToBoolean } from "@web/core/utils/strings";
import { DateTimeField } from "@web/views/fields/datetime/datetime_field";

// 0. Odoo 19 only offers time formats with seconds (13:00:00 / 1:00:00 PM).
//    Drop the seconds from the format the web client uses to display and edit.
for (const key of ["timeFormat", "dateTimeFormat"]) {
    let current;
    Object.defineProperty(localization, key, {
        get: () => current,
        set: (format) => {
            current = typeof format === "string" ? format.replace(/:ss/g, "") : format;
        },
        enumerable: true,
        configurable: true,
    });
}

const withNumeric = (options = {}) => ({ ...options, numeric: options.numeric ?? true });

// 1. Field widgets (form views, editable lists, kanban widgets, ...)
const patched = new WeakSet();
function patchFieldDescriptor(descriptor) {
    if (patched.has(descriptor)) {
        return;
    }
    const component = descriptor.component;
    if (component !== DateTimeField && !(component?.prototype instanceof DateTimeField)) {
        return;
    }
    patched.add(descriptor);
    for (const key of ["extractProps", "listViewWidth"]) {
        const original = descriptor[key];
        if (typeof original === "function") {
            descriptor[key] = (info, ...args) =>
                original({ ...info, options: withNumeric(info.options) }, ...args);
        }
    }
}

const fieldRegistry = registry.category("fields");
for (const [, descriptor] of fieldRegistry.getEntries()) {
    patchFieldDescriptor(descriptor);
}
// widgets registered later (lazy bundles, other modules)
fieldRegistry.addEventListener("UPDATE", ({ detail }) => {
    if (detail.operation === "add" && detail.value) {
        patchFieldDescriptor(detail.value);
    }
});

// 2. Formatters (readonly list cells, kanban, pivot, calendar popover, ...)
const formatterRegistry = registry.category("formatters");
for (const type of ["date", "datetime"]) {
    const original = formatterRegistry.get(type);
    const formatter = (value, options = {}) => original(value, withNumeric(options));
    formatter.extractOptions = (info) => ({
        ...original.extractOptions(info),
        numeric: exprToBoolean(info.options?.numeric ?? true),
    });
    formatterRegistry.add(type, formatter, { force: true });
}
