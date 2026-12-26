# More ideas for Cesium Kitchen

This document captures the owner's product preferences for future checkpoints.
Use the implementation spec and `AGENTS.md` for current checkpoint scope.

## When I open Kitchen

- I often get free food on campus and don't cook every day. Typical reasons to
  open Kitchen are finding a snack, using up an ingredient or leftovers, meal
  prep, and planning a dinner party.
- When I open it hungry, show both menus directly. **Make something now** shows
  quick snacks and meals I can probably make. **Use something up** starts with
  leftovers and ingredients I pick and shows what I can make with them.

## Grocery intake

- Keep the camera open for batch barcode scanning. Review and confirm the batch
  at the end, with editable quantities and dates.
- Reuse known barcode matches and try an online product lookup for unknown
  barcodes. If there's no useful match, let me choose from roughly 200 common
  items or enter a name. Save the confirmed match for future scans.

## Inventory and expiry

- Show one inventory row per product, with the combined quantity across its
  packages. Keep a separate optional expiry date and remaining quantity for each
  package. Recipe matching uses the combined amount. Suggest the package that
  expires first when choosing what to use.
- For example, an opened half-box of cornstarch expiring in May and an unopened
  box expiring in December display as about 1½ boxes in one row. A new scan adds
  another package to that row with its own date.
- I enter what I buy and keep rough estimates. When I choose a recipe, prompt me
  to check the amounts that matter. After cooking, let me mark items or packages
  as used up and optionally update what remains. Keep quantity updates quick.

## Recipe discovery

- Think of ingredients as a map of possible dishes to experiment with. Start
  with recipes I can make now and show which ingredient would unlock more
  dishes.
- Use both a small starter collection and recipes I save. The exact starter
  recipes and how snack ideas are presented are open decisions.
- Add pairings and techniques later as the collection grows.

## Leftovers and campus food

- Give leftovers a quick add flow and offer an optional reminder per leftover.
- Give campus food opportunities a place to save a name, time, and location.
  Make this a quick capture flow.

## Effort filters and uncertainty

- Use optional multi-select effort filters in **Make something now**. Examples
  are no cooking, 10 minutes, and I'm up for cooking. Selecting several shows
  ideas matching any selected option. With nothing selected, show all efforts.
- An ingredient with a stale quantity can still inform suggestions. Show it as
  something to check. Confirming it while choosing a dish also updates inventory.

## Flavor-first recipe map

- I usually start with a flavor I'm craving. Let me enter the recipe map that
  way, then explore dishes with related flavors across cuisines. Include dishes
  outside my usual rotation so I can discover more than the same few meals.
- Show which extra ingredient unlocks the most dishes I'd actually want to make.
  Prioritize saved recipes and show what a pinned recipe is missing.
- After an experiment, let me mark a dish **Make again** or leave a quick note,
  such as “better with lime.” Show those notes the next time I consider the dish.

## Dinner parties, shopping, and meal prep

- For a dinner party, pin candidate dishes, enter a guest count, and build one
  shopping list across the menu. Combine shared ingredients, account for what's
  probably on hand, flag ingredients to verify, and show what can be made ahead.
- For meal prep, save components such as rice, roast vegetables, and sauces as
  leftovers. Suggest ways to use them across several meals.
- Offer **Eat as-is** and **Turn into something else** for leftovers. A leftover
  reminder can surface both options.

## Staging inbox for AI parsing

- Provide one low-friction place to dump raw material. Initial uses include
  campus food messages, links or flyers, and unstructured cooking experiment
  notes. Capture first and sort or complete the details later.
- Let AI propose a structured draft for review. A campus opportunity draft can
  include name, time, location, and the original source. An experiment draft can
  include the dish, changes tried, what worked, and what to try next.
- Keep the original material alongside the draft. Let me review or edit the
  draft and then choose where to save it. Saved experiment notes should appear
  alongside the relevant recipe.
- When I open Kitchen hungry, surface a campus food opportunity happening soon
  alongside the two hungry menus.
