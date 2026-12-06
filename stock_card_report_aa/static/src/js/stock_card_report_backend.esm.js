import {Component, markup, onWillStart, xml} from "@odoo/owl";
import {registry} from "@web/core/registry";
import {useService} from "@web/core/utils/hooks";
import {standardActionServiceProps} from "@web/webclient/actions/action_service";

export class StockCardReportBackend extends Component {
    static template = xml`
        <div class="o_action h-100 overflow-auto bg-view" t-on-click="onClick">
            <div class="report_container" t-out="html"/>
        </div>`;
    static props = {...standardActionServiceProps};

    setup() {
        this.actionService = useService("action");
        this.orm = useService("orm");
        this.context = this.props.action.context || {};
        this.resModel = this.context.active_model;
        this.reportId = this.context.active_id;
        this.html = "";
        onWillStart(async () => {
            const result = await this.orm.call(this.resModel, "get_html", [], {
                context: this.context,
            });
            // Rendered server side by QWeb, hence already escaped
            this.html = markup(result.html || "");
        });
    }

    onClick(ev) {
        if (ev.target.closest(".o_stock_card_report_aas_print")) {
            this.printReport("qweb-pdf");
        } else if (ev.target.closest(".o_stock_card_report_aas_export")) {
            this.printReport("xlsx");
        }
    }

    async printReport(mode) {
        const action = await this.orm.call(
            this.resModel,
            "print_report",
            [[this.reportId]],
            {mode, context: this.context}
        );
        return this.actionService.doAction(action);
    }
}

registry
    .category("actions")
    .add("stock_card_report_aa_backend", StockCardReportBackend);
