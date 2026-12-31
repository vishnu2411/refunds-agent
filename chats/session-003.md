# Codex · session 003 · partial visible record

Manual UI follow-up. Native export unavailable. Intervening setup and Git messages, tools and later replies are absent.

## User

after trying out the UI I found some issues:

1. We cannot give the option to choose user, since its a demo and we have only 4 users we are good but when the users count increase it does not work
2. and we should not be having the option to switch between the users
3. the option is not seen once the user is selected

## Codex

I’ll remove the shopper list and account switcher, then check the chat controls after sign-in. I’ll also verify that the server rejects account changes during an active session.

Which option disappears after a user is selected?

## User

the home page

## Codex

I’ll keep a dedicated home page and add a visible Home link inside chat. The demo will use one server-configured shopper, and returning home will preserve the conversation so you can resume it or start a new one.

The Home and Resume chat flow passed in Chromium at mobile and desktop widths. I also verified that a pending quote survives a trip home and that New chat keeps the same shopper. All 25 automated tests passed.
