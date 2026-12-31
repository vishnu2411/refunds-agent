# Codex · session 004 · partial visible record

Manual record before final reply. Native export unavailable. Tool exchanges omitted.

## User

instead of making a default customer view add an authentication page and map the order to customer. for example when meera signs in meera should see the page my order and in order when selected an order the refund option should be gv=iven which redirects to a chat window

## Codex

I’ll replace the default shopper with sign-in, add a My Orders page, and open refund chat with the selected order already loaded. I’ll also test that Meera can’t access another customer’s order by changing the URL.

The backend now verifies a demo email and password, checks order ownership, and records the selected order as the first chat turn. I’ll connect the pages and test sign-out, incorrect passwords and attempts to open another shopper’s refund chat.

I verified the full flow in Chromium at mobile and desktop widths. Meera saw only her three orders. Selecting TH-1001 opened the reason choices directly, while TH-1009 asked which item to refund. I’ll finish the regression checks and document the demo logins.
