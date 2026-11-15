---
status: accepted
date: 2026-11-15
---

# Character identity is turned on per book

Amends [0006](0006-character-identity-anchored-register.md). The anchored register stays the model of character identity. It now applies to a book only after that book has been switched to it.

The hand-off's contract round made identity a capability of the conductor: a conductor that advertised it applied the identity rules to every book, "without a command". That had two faults. The same round promised that nothing changes for a client that does not use the feature, yet the rules refuse some cast mappings that were accepted before. And the other session's script windows assume the opposite, that identity applies "only when separately negotiated", with no way for a book to say so. The owner decided on 2026-11-15: identity is a property of the book.

The rule: a book is switched to the identity rules by one command. A book that never receives it keeps the earlier rules for accepting a cast and for what is shown. Once switched, a book stays switched.

## Considered options

- **Identity per conductor, as first written.** Rejected. One model, but the app would have to handle the identity rules before the conductor could be merged, and identity would have to work in window books first because the app is moving to windows.
- **Identity on from the first identity command a host happens to send** (a merge, a confirmed mapping). Rejected. Those come late. The rules change how the very first cast is accepted, so the switch has to be explicit and early.
- **A general list of features per book.** Rejected for now. The other features each start at a command of their own (a first fragment, a cast processor, voice capabilities). Identity is the only one without such a command.

## Rules

- **One command, no payload.** `enable_character_identity` follows the ordinary command rules: one receipt, one event, the usual revision guard. Sent again on a switched book, it is accepted and changes nothing.
- **The switch only goes one way.** The register and the listening horizon only grow, so there is no command to switch back.
- **A book that is not switched behaves as before the hand-off.** A cast is bound by candidate id, no speaker is derived, nothing is withheld by the listening horizon, and the commands that only make sense under identity are refused.
- **Switching a book that already has a cast converts it,** or is refused as a whole if the accepted cast cannot be converted. Nothing is half-switched.
- **A client can read the switch.** The snapshot and the bounded head carry a flag that is present only on a switched book, so a book that is not switched keeps the bytes it had.
- **Analysis follows the book.** A switched book gets one reconcile per chapter prefix; a book that is not switched gets one over the whole book, as the contract already said for a conductor without identity.
- **Window books wait.** The command is refused on a window book, and a switched book cannot take its first fragment, until identity in window books is specified.

## Consequences

- Two models live side by side until the app switches every new book and a later version retires the earlier one. The earlier one is the model 0006 rejected; it remains only so that existing books and the existing app keep working.
- The hand-off conductor can be merged before the app changes: a host that never sends the command sees no difference in cast acceptance.
- The contract proposal changes meaning before release: the identity token now says that a conductor can switch a book, not that it applies the rules to every book. No released conductor advertised it, so no new token is needed.
- A cast accepted under the earlier rules can contain what the identity rules forbid (two characters sharing lines). Switching such a book is refused, and the listener or the app has to repair the cast first.
