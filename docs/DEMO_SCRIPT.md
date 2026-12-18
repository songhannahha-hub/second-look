# 90-second demo

Start with `make demo`, open http://127.0.0.1:8000, press Reset. Everything here is offline. If the browser fails, run `make four` and talk over the table.

**0:00 to 0:15. The buyer is waiting.** Point at the conversation.
"She wants 120 packs. We asked whether two deliveries are all right, and she said she'd check. So do we chase her? Transfer is confirmed, so hub 2 can send 50 to join 70 here. Yes or no, she gets one delivery. There is nothing to ask."

**0:15 to 0:40. Same words, different answers.** Click *Not yet known*, then *No*, then type 20 in the hold box.
"If the transfer isn't known yet, we ask our own dispatch, not her. If it's off, her answer finally matters, and here is the message to send. If hub 2 loses 20 of each color, we can only make 100. Asking her now would be a waste of her time."

**0:40 to 0:55. Who is allowed to say yes.** Set the hold back to 0. Click *Sales claims approval*, then *Buyer agrees to two trips*.
"Our own salesperson saying she agreed changes nothing. Her yes does, because it answers the question just before it. Every field points to the words behind it." Click the quote.

**0:55 to 1:10. Approval can go stale.** Enter a name, press *Approve*, then *Let another order take 10 packs*, then *Hold the stock*.
"Someone else took stock in between, so the approval no longer counts."

**1:10 to 1:20. A real mistake.** Choose T08, set the transfer to *No*, open *Compare other methods*.
"The buyer first wanted one trip, then changed her mind. The supplied SQL reads all the messages as one block and keeps the old answer."

**1:20 to 1:30. What has been measured.** Open *Test results*.
"Rules got 90 of 104 test actions right. With perfect interpretation, the router avoids 22 needless questions and keeps all ten necessary ones. Claude hasn't been tested yet, so I'm not claiming anything for it."

If Claude has been run by the time you present, replace the last sentence with the actual result, whichever way it went.
