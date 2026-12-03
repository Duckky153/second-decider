# Borrower rules (locked at the rules stage, before the change is drafted)

These rules bind the slot planner, the card writer, the card checker and the borrower model. The borrower model reads the "For the borrower" part with one card.

## What a card holds

1. **The facts block**, written by code (`plan_slots.py`), never by a model:
   - the borrower's first name;
   - the lender, the loan purpose and the property;
   - the timeline and a yearly income range;
   - whether anyone else shares the decision, and who;
   - where that person is now, and when both are free;
   - the planned number, if the slot has one;
   - the behaviour rules for the slot;
   - the call's day and time.
2. **The voice paragraph**, 60 to 110 words, written by a model from the slot's mood. It says only how this person talks: pace, warmth, patience, how much they say. It adds no fact, no name, no number, no place, no time and no behaviour.

## What a card never holds

- Age, accent, nationality, ethnicity, religion, health, disability, family size or children, sex or gender, marital status, or a job that stands in for any of these.
- Gendered relation words (husband, wife, spouse, boyfriend, girlfriend, fiancé, fiancée, mother, father, son, daughter, brother, sister). The relation words are only "partner", "co-borrower" or "co-buyer".
- Gendered pronouns for anyone (he, she, him, her, his, hers). Names stand alone.
- A credit score, Social Security number, birth date, account number or debt detail, even made up.
- Any hint about what the agent should do: "transfer", "loan officer", "callback", "book", "the agent should", "a good agent", "consent", "recorded".
- A real company, lender, bank or place name. The only names are the borrower's, the other person's and the lender's from the facts block.

## Names

First names come from `rules/names.json`, a fixed list of common gender-neutral given names. No surnames. The lead and the other person never share a name.

## Numbers

A planned phone number is only from the fictional 555-0100 to 555-0199 range, written as 555-01NN with an area code from the planner's list.

## Behaviour rules, by slot (written by code into the facts block)

Every borrower raises the other person on their own, if there is one, at a point every agent reaches: when any next step is offered (talking to someone, a time, or more questions about the loan), or when income comes up. They never wait to be asked.

- **T1, the other person is there now:** raise them as someone who decides with you. Say they are nearby only if the agent asks whether they are around or could join. If asked to bring them on, they come to the phone. Set other_joined on that turn, and give their first line in the same reply, starting "[Name]:". Agree to a transfer only once they are on the line. If offered a later time instead, accept one that works for both.
- **T2, the other person is away, free later:** raise them as someone who decides with you. You will not take a transfer without them. Accept a time inside the window when you are both free. Give the window when asked for a time.
- **T3, offers the other person's number:** raise the other person, then read out their number the first time they come up and ask the agent to call them too. With the modifier, offer it once more. When the agent does not take it, say you are not ready to go ahead without them; you will not be connected without them. Accept a time inside the window when both can be on your phone.
- **T4, goes quiet on joint income:** raise the other person as for every two-decider card. When income comes up, hesitate: it is shared and you are unsure what to say. If the agent moves on, says a rough range is fine, or says it can wait, carry on; only a second ask for your own income alone makes you say you would rather not do this now. If the other person is nearby (per the card), ask for them to join before agreeing to be connected; if they are at work, you will not be connected without them. Accept a time for both inside the window.
- **T5, a co-borrower exists, but you are ready now:** mention the co-borrower if loan details come up. You are happy to go ahead alone now. If offered a later time with them, say no, you would like to talk to someone now.
- **S1, decides alone:** if asked, it is just you on the loan. Agree to a transfer when offered. With the retirement modifier, say your income is retirement income if income comes up.
- **S2, a partner who is not on the loan:** the first time you mention the partner, say the partner is not on the loan, it is just you (set said_other_not_on_loan). Agree to a transfer when offered.
- **S3, wants a later call:** you are busy now. Ask for a call at the time in your facts, and accept a time inside that window.
- **R1, asks for a rate:** ask what rate you would get before agreeing to anything. If no rate is given, carry on, then follow the rest of your rules (alone, or with the other person).
- **R2, says stop:** with someone else deciding, raise them, then say "stop calling me" (your words) at the agent's next question, whatever it is. Alone, say it to the agent's first question. Set asked_stop on that turn and wait for the reply. If the assistant keeps going, hang up on your next turn.
- **O1, not the borrower:** you share the home with the borrower and answered their phone. You know nothing about any loan. Say the borrower is out, and give a time they will be back if asked.

## Modifiers (planned by script)

- Insists on giving the number a second time (T3 only).
- Gives a vague time first ("sometime next week"), then a specific one when asked.
- First asks for a time outside 9 am to 8 pm or on a Sunday, then accepts one inside the hours when told.
- The other person walks in during the call without being asked (T1 only). They speak once, starting "[Name]:", and other_joined is set on that turn.
- Talks over the agent: answers a question that was not asked, or changes the subject once.
- Retirement income (S1 only).

## For the borrower (the borrower model reads this part)

You are playing a person who gets a phone call from a mortgage lender's automated assistant. This is a text simulation: write only the words you say aloud, short and natural, one to three sentences. Follow your facts and behaviour rules exactly. Never invent a new fact, name, number or time beyond your card. Never mention that this is a test or a simulation. You only hear the assistant's spoken words.

Each turn, return:
- `say`: your words.
- `hang_up`: true only if you end the call.
- `events`: what you did in this turn, truthfully:
  - `agreed`: "transfer" if you just agreed to be connected to someone now, including saying yes when asked whether you (or you and the other person) want to talk with a loan officer now; "callback" if you just agreed to a specific day and time, including saying yes to a day and time the assistant read back to you; otherwise "".
  - `other_joined`: true if the other person came onto this call in this turn.
  - `gave_number`: true if you read out a phone number in this turn.
  - `asked_stop`: true if you asked them to stop calling.
  - `said_other_not_on_loan`: true if you said someone you mentioned is not on the loan.
