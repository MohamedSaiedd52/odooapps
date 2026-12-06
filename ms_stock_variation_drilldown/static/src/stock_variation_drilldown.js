import { patch } from "@web/core/utils/patch";
import { StockValuationReportController } from "@stock_account/stock_valuation/controller";

patch(StockValuationReportController.prototype, {
    async loadReportData() {
        await super.loadReportData(...arguments);
        // The stock valuation accounts are the ones listed under Initial Balance
        // and Ending Stock; the other Stock Variation sub-lines are counterparts.
        const valuationAccountIds = new Set(
            [
                ...Object.keys(this.data.initial_balance.lines_by_account_id),
                ...Object.keys(this.data.ending_stock.lines_by_account_id),
            ].map((id) => parseInt(id))
        );
        for (const line of this.data.stock_variation.lines) {
            if (valuationAccountIds.has(line.account_id)) {
                line.method = () => this.openStockVariation([line.account_id]);
            }
        }
    },

    async openStockVariation(accountIds = false) {
        const action = await this.orm.call(
            "ms.stock.variation.line",
            "action_open_breakdown",
            [],
            {
                date: this.state.date.toISODate() || false,
                account_ids: accountIds || false,
            }
        );
        return this.actionService.doAction(action);
    },
});
