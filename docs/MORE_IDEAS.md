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

See the [mobile Flavor map mockup](mockups/flavor-map.png) for the trail layout.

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

### Markdown agent for the inbox

- Define a Kitchen inbox agent in Markdown that I can invoke with a raw dump.
  Put its instructions, example inputs, and draft formats in the repository so
  they are easy to read and revise. Start with this agent workflow before
  considering an AI feature inside the app.
- A single dump can produce several drafts. In addition to campus food tips and
  experiment notes, try grocery receipts, takeout or fridge photos, recipe
  links, dishes I want to recreate, dinner-party constraints, and rough notes
  about what I used up or have left.
- The agent should link to the original input, flag uncertain details, and
  provide drafts for review before any inventory updates, reminders, or other
  changes are applied.

### Starter recipe preferences

- I generally prefer cooked vegetables, especially over raw tomatoes. Favor
  cooked vegetables in the starter collection and in default recommendations.
  My preference on cooked tomatoes is still open.
- Explore bright and crunchy flavors through options like crisp tofu with
  blistered broccoli, lemon rice with toasted peanuts, and roasted chickpeas
  with lemon tahini. Other starter candidates include ginger-scallion egg fried rice,
  quesadillas with cooked vegetables, and white bean and garlic toast. I also
  dislike kimchi, so leave it out of the starter collection and defaults.

### More ways to explore the map

- Accept a craving in plain language and propose editable flavor, texture, and
  temperature tags. Let me skip tags or combine several.
- From a dish, let me keep a quality such as crunch or heat while changing the
  technique or cuisine. Explain the connection through specific dishes, and
  label loose adaptations as such.
- Show a dish I can probably make now, one that needs an extra ingredient, and
  one farther afield worth saving. Show what puts each dish in its group.
- Save exploration trails, such as a week of trying tamarind. Resume with
  something I haven't tried. Let quick feedback such as “more like this” or
  “less sweet” guide the next suggestions.

### More starter candidates

- Peanut butter, banana, and cinnamon toast for a quick sweet snack.
- Peanut-lime noodles with sautéed cabbage.
- Sheet-pan chickpeas and vegetables with lemon tahini for meal prep and wraps.
- Lentil stew as a make-ahead dinner party option. A cooked tomato version is
  an open option depending on my preference.
- Soy-ginger tofu with broccoli, with a choice between using cornstarch for a
  crisp coating or to thicken the sauce.

### Cuisine preferences and meat dishes

- I especially like Mexican, Chinese, Japanese, Korean barbecue-style, and
  Indian food. I like meat. Include it throughout the starter collection,
  including quick meals, meal prep, and dinner-party options.
- Use these cuisines as starting points in the flavor map. A craving for
  charred, savory meat might lead to carne asada, bulgogi, or chicken tikka.
  Explain what connects the dishes and what makes each one distinct.
- Mexican starter ideas include carne asada tacos with roasted salsa and
  shredded chicken tinga quesadillas.
- Chinese starter ideas include cumin beef with cooked onions and ginger-scallion
  chicken with rice.
- Japanese starter ideas include oyakodon and chicken teriyaki bowls with
  blistered broccoli.
- Korean barbecue-style starter ideas include bulgogi rice bowls with sautéed
  onions and mushrooms, and grilled pork belly with grilled scallions.
- Indian starter ideas include chicken tikka, keema matar, and tandoori-style
  chicken thighs. Include approachable versions for weeknights and options
  that scale for friends.
- Build shopping-list links around ingredients that open several paths. For
  example, chicken thighs can lead to tinga, teriyaki, or tandoori-style
  chicken depending on the flavor I want.

## Ingredient inventory preview

- Hovering over an ingredient in a recipe opens a compact preview. Keyboard
  focus and a tap should open it too. Show the rough amount on hand across
  packages alongside the amount the recipe needs. Keep unknown amounts and
  incompatible units visible so I can check them.
- Show the earliest known expiry among packages that still have some left.
  Color the expiry by urgency and include a text label so the meaning is
  available without color. Flag any packages with unknown dates separately.
- Include a link to the ingredient's inventory detail or to its highlighted row
  in the inventory table. I should be able to follow that link from the preview.

## Buy or make missing ingredients

- If a recipe calls for an ingredient that I can buy or make from another
  saved recipe, consider both options when checking what I can cook. Treat any
  usable amount I already have as part of the total and work out the shortfall.
- For example, if the tacos need 4 tablespoons of habanero sauce and I have 1,
  show the 3-tablespoon gap. Offer to add the sauce to my shopping list or open
  a linked sauce recipe. Show whether I have the ingredients to make it, what
  else I'd need, and the batch yield so I can judge whether it's worth making.
- Use the selected path in the shopping list and cooking plan. For the make
  path, include only missing components on the shopping list and schedule the
  sauce before the tacos. Count shared stock once across recipes and stop
  following recipe links if a dependency loops back on itself.

## Interface ideas

- **Resume where I left off.** Remember the last useful screen on this device,
  such as the flavor trail, a recipe, or the dinner-party menu. Preserve
  relevant filters and the selected tab. When I follow a direct link, open
  that destination. If the previous item is gone or unavailable, open the
  hungry view. Keep **Scan** and **Inbox** one tap away.
- **Hungry view.** Show a couple of options from both **Make something now**
  and **Use something up** up front. Put a campus food opportunity happening
  soon in a compact row above them.
  See the [mobile Hungry view mockup](mockups/hungry-view.png) for layout.
  Effort filters support multiple selections or none. When **No cooking**
  is the only selection, show ready-to-eat options.
- **Flavor trails.** Start with a swipeable strip of related dishes. Show
  what links them and what I'd need to make each one. Offer a wider map for
  longer exploration.
- **Batch scanner.** Keep the camera open, acknowledge each scan, and collect
  the batch in a drawer. Combine repeated scans in one row with a package
  count. At review, expand for separate expiry dates and put unrecognized
  items at the top.
- **Ingredient decisions.** Show amounts on the recipe line, such as
  **Habanero sauce · 1 of 4 tbsp**. Open the inventory preview and buy-or-make
  choices from that line. Show linked homemade options in place with their
  batch yields and ingredient checks.
- **After cooking.** Offer quick **Used up**, **Some left**, and **Save
  leftovers** actions. Show ingredients from the dish and let me record a
  rough remaining amount or enter a specific one.
- **Inbox.** Use one composer for capture and a stack for reviewing drafts
  later. Keep the original one tap away. Let me accept individual drafts and
  leave uncertain ones for later.
- **Dinner parties.** Pin dishes to a board with **Menu**, **Shop**, and
  **Prep** views. Set the guest count once, combine shared ingredients in the
  shopping list, and order make-ahead dishes and sauces in the prep view.
