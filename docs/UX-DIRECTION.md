# Ledger UX direction

Keep the amount-first flow and four destinations: Home, Activity, Accounts, and More. Use warm neutral surfaces, forest green accents, self-hosted Geist, and tabular currency figures. Pair each navigation icon with a label. Keep Add expense beside the navigation as a separate action. Home leads with monthly spending and net worth, followed by recent expenses. At wide widths, the two summaries sit side by side. The spending card charts actual daily totals, shows zero for a month with no expenses, and links to Reports.

The [mobile visual sample](UX-MOBILE-MOCKUP.svg) records the original Home and Add concept with synthetic data.

On phones, keep Home's summary cards compact so the start of the recent expenses list appears sooner. The spending card requests only amount and date for its calculation. Home refreshes when it reopens after adding expenses.

On phones, float the navigation and plus button above the safe area. On desktop, use a left sidebar with a labeled Add expense action. Keep forms narrow and leave space below page content for the floating controls. Follow [Apple's tab bar guidance](https://developer.apple.com/design/human-interface-guidelines/tab-bars) and [WCAG 2.2](https://www.w3.org/TR/WCAG22/).

Activity displays the month total until a search or filter is applied, then shows the total for matching expenses. Accounts keeps balance and history actions visible and fits them alongside the balance on wider screens. Tools have a Back to settings link, and appearance and dashboard controls are grouped in Settings.

[Mobile wireframes](UX-WIREFRAMES.md) show the primary paths. Review them against [the UX acceptance checklist](UX-REVIEW.md) when implementing each screen.

## Shared states

| State | Pattern |
|---|---|
| Empty | Explain what belongs on the screen and provide one next action. Missing balances or snapshots display as unavailable. Show zero for a complete period with zero expenses. |
| Loading | Keep the shell usable, reserve space where content will appear, and announce loading once to assistive technology. |
| Error | Keep entered values, explain which operation failed, and offer retry. Keep confirmed data visible if a later refresh fails. |
| Saved | Return to the relevant list and announce the action. Show the new or changed row in its normal position. |
| Delete | Name the record and consequence in the confirmation. Preserve history by archiving accounts. Reassign expenses before deleting a category they use. |

Use a semantic form and visible labels for editable fields. Keep amount first, then category, description, and date. Default date to today in the owner's calendar. Display the chosen category before saving. Keep optional notes collapsed until requested. For account balances, show the observation date and whether the account is an asset or liability.

## Implementation order

#10 establishes navigation, shared tokens, and reusable states. #17–#23 fill in expense entry, Activity, and Home. #11–#15 fill in account and category management. #28 and #69 cover workflow validation.
