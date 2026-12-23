## Topic: it takes money
- Design: what is sold, price, currency and tax; what the buyer gets and when; what happens on a refused card, a double click, a closed window, a refund and an ended subscription. Usual requirement: "R-n Paying twice by accident is not possible. Pass: two quick presses make one charge in the provider's test mode".
- Technical: a hosted payment page, so card numbers never reach this app. The provider's own message to the server decides that something is paid, never the browser; the same message twice changes nothing. Test mode for all building.
- Epics: an epic of its own, after the thing being sold works.
- Tasks: open the provider account and pass its identity check (days, not minutes); ask an accountant about tax. Both due at release.
