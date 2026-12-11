"""End-to-end graph scenarios. IDs match docs/TEST_CASES.md."""

from restaurant_agent.llm import OrderExtraction, RuleBasedOrderParser
from restaurant_agent.state import Status

# ============================================================== extract_order (LLM)


def test_tc01_out_of_scope_input_is_rejected(chat):
    c = chat()
    t = c.say("What's the weather in Delhi today?")
    assert t["status"] == Status.OUT_OF_SCOPE
    assert "not a general-purpose" in t["reply"]
    assert t["awaiting_input"] == "order"
    assert c.debug["order_failures"] == 0  # out-of-scope is not an order retry


def test_tc02_order_without_dish_asks_for_dish(chat):
    c = chat()
    t = c.say("I want to order")
    assert t["status"] == Status.ORDER_INCOMPLETE
    assert t["awaiting_input"] == "order"


def test_tc03_multiple_dishes_rejected(chat):
    c = chat()
    t = c.say("2 pizzas and 3 dosas")
    assert t["status"] == Status.ORDER_INCOMPLETE
    assert "one dish" in t["reply"]


def test_tc04_missing_quantity_then_bare_number(make_service):
    from tests.conftest import Chat

    class NoQtyParser(RuleBasedOrderParser):
        def extract_order(self, text):
            return OrderExtraction(intent="order", dish_name="Masala Dosa", quantity=None, multiple_dishes=False)

    c = Chat(make_service(parser_cls=NoQtyParser))
    t = c.say("I want masala dosa")
    assert t["status"] == Status.ORDER_INCOMPLETE
    assert "How many" in t["reply"]
    t = c.say("2")
    assert t["status"] == Status.SERVED
    assert t["order"]["required_qty"] == 2


def test_tc05_exit_at_order_prompt(chat):
    c = chat()
    t = c.say("bye")
    assert t["status"] == Status.SESSION_ENDED_BY_USER
    assert t["session_ended"] and not t["redirect_to_home"]


# ============================================================== order_confirm


def test_tc06_available_order_is_cooked_and_served(chat):
    c = chat()
    t = c.say("2 margherita pizzas please")
    assert t["status"] == Status.SERVED
    assert t["session_ended"] is True
    assert "Thank you" in t["reply"]
    assert t["order"] == {
        "dish_name": "Margherita Pizza", "required_qty": 2, "available_qty": 10,
        "unit_price": 299, "total_price": 598, "menu_item_id": "M001",
    }
    assert c.statuses == ["AWAITING_ORDER", "ORDER_EXTRACTED", "ORDER_AVAILABLE", "COOKED", "SERVED"]
    assert c.service.menu.get("M001").available_qty == 8  # stock consumed


def test_tc07_partial_accept(chat):
    c = chat()
    t = c.say("5 farmhouse pizza")
    assert t["status"] == Status.ORDER_PARTIALLY_AVAILABLE
    assert t["order"]["available_qty"] == 3
    assert [o["id"] for o in t["options"]] == ["accept_partial", "new_order", "end"]
    t = c.say("yes, the 3 is fine")
    assert t["status"] == Status.SERVED
    assert t["order"]["required_qty"] == 3
    assert t["order"]["total_price"] == 3 * 399
    assert Status.PARTIAL_ACCEPTED in c.statuses


def test_tc08_partial_then_new_order_in_same_reply(chat):
    c = chat()
    c.say("5 butter chicken")
    t = c.say("no, give me 2 masala dosa instead")
    assert t["status"] == Status.SERVED
    assert t["order"]["dish_name"] == "Masala Dosa"
    assert t["order"]["required_qty"] == 2


def test_tc09_partial_then_end(chat):
    c = chat()
    c.say("4 butter chicken")
    t = c.say("end")
    assert t["status"] == Status.SESSION_ENDED_BY_USER
    assert t["session_ended"] and not t["redirect_to_home"]


def test_tc10_out_of_stock_dish(chat):
    c = chat()
    t = c.say("1 chicken burger")
    assert t["status"] == Status.ORDER_NOT_AVAILABLE
    assert t["order"]["available_qty"] == 0
    assert "Sorry" in t["reply"]
    assert [o["id"] for o in t["options"]] == ["new_order", "end"]
    assert "out of stock" in c.debug["final_message"]


def test_tc11_dish_not_on_menu(chat):
    c = chat()
    t = c.say("I want 2 sushi")
    assert t["status"] == Status.ORDER_NOT_AVAILABLE
    assert t["order"]["available_qty"] == 0
    assert "not on the menu" in c.debug["final_message"]


def test_tc12_not_available_then_new_order(chat):
    c = chat()
    c.say("1 chicken burger")
    t = c.say("new_order")
    assert t["status"] == Status.NEW_ORDER_REQUESTED
    assert t["awaiting_input"] == "order"
    t = c.say("3 garlic naan")
    assert t["status"] == Status.SERVED


def test_tc13_order_retry_limit_ends_session(chat):
    c = chat()
    c.say("1 chicken burger")
    c.say("something else")
    c.say("2 fish and chips")
    c.say("something else")
    t = c.say("I want 1 sushi platter")  # not on the menu
    assert t["status"] == Status.ORDER_RETRY_LIMIT_REACHED
    assert t["session_ended"] and t["redirect_to_home"]
    assert c.debug["order_failures"] == 3
    assert "maximum number of retries" in t["reply"]


def test_tc14_partial_at_retry_limit_offers_only_accept_or_end(chat):
    c = chat()
    c.say("1 chicken burger")
    c.say("other")
    c.say("1 fish and chips")
    c.say("other")
    t = c.say("2 gulab jamun")  # only 1 in stock -> 3rd failure
    assert t["status"] == Status.ORDER_PARTIALLY_AVAILABLE
    assert [o["id"] for o in t["options"]] == ["accept_partial", "end"]
    t = c.say("accept_partial")
    assert t["status"] == Status.SERVED


def test_tc15_unclear_decision_is_reasked(chat):
    c = chat()
    c.say("1 chicken burger")
    t = c.say("hmm")
    assert t["status"] == Status.DECISION_UNCLEAR
    assert t["awaiting_input"] == "decision"
    t = c.say("2")  # option number 2 = end
    assert t["status"] == Status.SESSION_ENDED_BY_USER


# ============================================================== cook


def test_tc16_cook_fails_then_new_order_succeeds(chat):
    c = chat(cook=[False])
    t = c.say("1 chicken biryani")
    assert t["status"] == Status.COOK_FAILED
    assert "couldn't cook" in t["reply"]
    assert [o["id"] for o in t["options"]] == ["new_order", "end"]
    assert "node=cook" in c.debug["final_message"]
    t = c.say("2 mango lassi")
    assert t["status"] == Status.SERVED


def test_tc17_cook_fails_then_end(chat):
    c = chat(cook=[False])
    c.say("1 chicken biryani")
    t = c.say("I'd like to end")
    assert t["status"] == Status.SESSION_ENDED_BY_USER


def test_tc18_cook_retry_limit(chat):
    c = chat(cook=[False, False])
    c.say("1 chicken biryani")
    t = c.say("2 masala dosa")
    assert t["status"] == Status.COOK_RETRY_LIMIT_REACHED
    assert t["session_ended"] and t["redirect_to_home"]
    assert c.debug["cook_failures"] == 2


def test_tc19_failed_cook_does_not_consume_stock(chat):
    c = chat(cook=[False])
    c.say("2 chicken biryani")
    assert c.service.menu.get("M003").available_qty == 8


# ============================================================== serve


def test_tc20_serve_fails_then_new_order_succeeds(chat):
    c = chat(serve=[False])
    t = c.say("1 paneer butter masala")
    assert t["status"] == Status.SERVE_FAILED
    assert "couldn't serve" in t["reply"]
    assert "node=serve" in c.debug["final_message"]
    t = c.say("new order")
    t = c.say("1 paneer butter masala")
    assert t["status"] == Status.SERVED


def test_tc21_serve_fails_then_end(chat):
    c = chat(serve=[False])
    c.say("1 veg hakka noodles")
    t = c.say("end")
    assert t["status"] == Status.SESSION_ENDED_BY_USER


def test_tc22_serve_retry_limit(chat):
    c = chat(serve=[False, False])
    c.say("1 veg hakka noodles")
    t = c.say("1 masala dosa")
    assert t["status"] == Status.SERVE_RETRY_LIMIT_REACHED
    assert t["session_ended"] and t["redirect_to_home"]
    assert c.debug["serve_failures"] == 2


def test_tc23_mixed_failures_are_counted_per_stage(chat):
    c = chat(cook=[False], serve=[False])
    c.say("1 chicken burger")            # order failure 1
    c.say("1 chicken biryani")           # cook failure 1
    t = c.say("1 masala dosa")           # serve failure 1
    assert t["status"] == Status.SERVE_FAILED
    d = c.debug
    assert (d["order_failures"], d["cook_failures"], d["serve_failures"]) == (1, 1, 1)
    t = c.say("1 garlic naan")
    assert t["status"] == Status.SERVED


# ============================================================== state / final_message


def test_tc24_final_message_has_node_and_issue_and_is_hidden_from_user(chat):
    c = chat(cook=[False])
    t = c.say("1 chicken biryani")
    fm = c.debug["final_message"]
    assert fm.startswith("node=cook | status=COOK_FAILED | issue=cooking 1 x Chicken Biryani failed")
    assert "final_message" not in t
    assert fm not in t["reply"]


# ============================================================== menu questions


def test_tc39_menu_question_is_answered_not_out_of_scope(chat):
    c = chat()
    t = c.say("Do you have Pizzas ?")
    assert t["status"] == Status.MENU_INQUIRY
    assert "Margherita Pizza" in t["reply"] and "Farmhouse Pizza" in t["reply"]
    assert "₹299" in t["reply"]
    assert t["awaiting_input"] == "order"
    assert c.debug["order_failures"] == 0
    t = c.say("2 farmhouse pizza")
    assert t["status"] == Status.SERVED


def test_tc40_menu_question_reports_sold_out(chat):
    c = chat()
    t = c.say("is there any burger?")
    assert t["status"] == Status.MENU_INQUIRY
    assert "Chicken Burger" in t["reply"] and "sold out" in t["reply"]


def test_tc41_unknown_dish_question_lists_menu(chat):
    c = chat()
    t = c.say("do you have sushi?")
    assert t["status"] == Status.MENU_INQUIRY
    assert "couldn't find" in t["reply"]
    assert len(t["menu_items"]) == 12  # whole menu shown as cards


def test_tc42_menu_question_at_decision_point_keeps_options(chat):
    c = chat()
    c.say("1 chicken burger")
    t = c.say("what else do you have?")
    assert t["status"] == Status.MENU_INQUIRY
    assert t["awaiting_input"] == "decision"
    assert [o["id"] for o in t["options"]] == ["new_order", "end"]
    assert "What would you like to do?" in t["reply"]
    t = c.say("give me 2 masala dosa instead")
    assert t["status"] == Status.SERVED


def test_tc43_order_phrased_as_question_is_still_an_order(chat):
    c = chat()
    t = c.say("Can I get 2 margherita pizzas?")
    assert t["status"] == Status.SERVED


def test_tc44_llm_menu_answer_is_used(make_service):
    from tests.conftest import Chat

    class LLMLike(RuleBasedOrderParser):
        def extract_order(self, text):
            return OrderExtraction(
                intent="menu_question", dish_name=None, quantity=None, multiple_dishes=False,
                menu_answer="Yes! Margherita (₹299) and Farmhouse (₹399). Want one?",
            )

    c = Chat(make_service(parser_cls=LLMLike))
    t = c.say("pizza options?")
    assert t["reply"] == "Yes! Margherita (₹299) and Farmhouse (₹399). Want one?"


# ============================================================== menu cards + quantity picker


def test_tc45_show_menu_returns_all_dishes_as_cards(chat):
    c = chat()
    t = c.say("Show me your menu")
    assert t["status"] == Status.MENU_INQUIRY
    assert len(t["menu_items"]) == 12
    burger = next(i for i in t["menu_items"] if i["id"] == "M008")
    assert burger == {"id": "M008", "name": "Chicken Burger", "category": "Burgers", "price": 179, "veg": False, "available_qty": 0}


def test_tc46_question_about_a_category_shows_only_those_cards(chat):
    c = chat()
    t = c.say("Do you have pizzas?")
    assert [i["name"] for i in t["menu_items"]] == ["Margherita Pizza", "Farmhouse Pizza"]


def test_tc47_pick_dish_then_quantity_capped_by_stock(chat):
    c = chat()
    c.say("show me the menu")
    t = c.say("select_dish:M002")
    assert t["status"] == Status.QUANTITY_REQUESTED
    assert t["quantity_prompt"] == {"menu_item_id": "M002", "dish_name": "Farmhouse Pizza", "max_qty": 3, "unit_price": 399}
    assert "3 available" in t["reply"]
    assert t["menu_items"] == []  # cards cleared once a dish is picked
    t = c.say("2")
    assert t["status"] == Status.SERVED
    assert t["order"]["required_qty"] == 2 and t["quantity_prompt"] is None


def test_tc48_pick_dish_from_cards_at_decision_point(chat):
    c = chat()
    c.say("1 chicken burger")  # not available -> decision
    t = c.say("what else do you have?")
    assert t["menu_items"]
    t = c.say("select_dish:M006")
    assert t["status"] == Status.QUANTITY_REQUESTED
    assert t["quantity_prompt"]["max_qty"] == 12
    t = c.say("3")
    assert t["status"] == Status.SERVED and t["order"]["dish_name"] == "Masala Dosa"


def test_tc49_pick_sold_out_dish_goes_through_order_confirm(chat):
    c = chat()
    t = c.say("select_dish:M012")
    assert t["status"] == Status.ORDER_NOT_AVAILABLE
    assert t["order"]["available_qty"] == 0


def test_tc50_quantity_typed_in_words_after_pick(make_service):
    from tests.conftest import Chat

    class NumberOnly(RuleBasedOrderParser):
        def extract_order(self, text):  # LLM reads "3 please" as an order without a dish
            return OrderExtraction(intent="order", dish_name=None, quantity=3, multiple_dishes=False)

    c = Chat(make_service(parser_cls=NumberOnly))
    c.say("select_dish:M001")
    t = c.say("3 please")
    assert t["status"] == Status.SERVED
    assert (t["order"]["dish_name"], t["order"]["required_qty"]) == ("Margherita Pizza", 3)


# ============================================================== single-dish questions + scope


def test_tc52_single_dish_question_offers_to_order_it(chat):
    c = chat()
    t = c.say("Do you have chicken biryani?")
    assert t["status"] == Status.MENU_INQUIRY
    assert "Would you like to order Chicken Biryani?" in t["reply"]
    assert [i["id"] for i in t["menu_items"]] == ["M003"]
    assert t["quantity_prompt"] == {"menu_item_id": "M003", "dish_name": "Chicken Biryani", "max_qty": 8, "unit_price": 349}


def test_tc53_yes_opens_quantity_prompt(chat):
    c = chat()
    c.say("is masala dosa available?")
    t = c.say("yes")
    assert t["status"] == Status.QUANTITY_REQUESTED
    assert t["quantity_prompt"]["dish_name"] == "Masala Dosa"
    t = c.say("2")
    assert t["status"] == Status.SERVED and t["order"]["required_qty"] == 2


def test_tc54_yes_with_quantity_orders_directly(chat):
    c = chat()
    c.say("do you have mango lassi?")
    t = c.say("yes, 3 please")
    assert t["status"] == Status.SERVED
    assert (t["order"]["dish_name"], t["order"]["required_qty"]) == ("Mango Lassi", 3)


def test_tc55_no_declines_suggestion(chat):
    c = chat()
    c.say("do you have garlic naan?")
    t = c.say("no thanks")
    assert t["status"] == Status.MENU_INQUIRY
    assert "No worries" in t["reply"]
    assert t["quantity_prompt"] is None
    assert c.debug["order_failures"] == 0


def test_tc56_sold_out_single_dish_is_not_offered(chat):
    c = chat()
    t = c.say("is the chicken burger available?")
    assert "sold out" in t["reply"]
    assert t["quantity_prompt"] is None


def test_tc57_quantity_picker_token_orders_without_llm(chat):
    c = chat()
    t = c.say("order_dish:M002:3")
    assert t["status"] == Status.SERVED
    assert (t["order"]["dish_name"], t["order"]["required_qty"]) == ("Farmhouse Pizza", 3)


def test_tc58_picker_token_at_decision_point(chat):
    c = chat()
    c.say("1 chicken burger")
    t = c.say("order_dish:M006:2")
    assert t["status"] == Status.SERVED and t["order"]["dish_name"] == "Masala Dosa"


def test_tc59_single_dish_question_at_decision_then_yes(chat):
    c = chat()
    c.say("1 fish and chips")  # not available -> decision
    t = c.say("do you have butter chicken?")
    assert t["status"] == Status.MENU_INQUIRY and t["awaiting_input"] == "decision"
    assert t["quantity_prompt"]["max_qty"] == 2
    t = c.say("yes")
    assert t["status"] == Status.QUANTITY_REQUESTED
    t = c.say("2")
    assert t["status"] == Status.SERVED


def test_tc60_restaurant_trivia_is_out_of_scope(chat):
    c = chat()
    t = c.say("Who made this restaurant?")
    assert t["status"] == Status.OUT_OF_SCOPE


def test_off_menu_dish_with_quantity_is_not_listed_not_out_of_scope(chat):
    c = chat()
    t = c.say("2 tacos")
    assert t["status"] == Status.ORDER_NOT_AVAILABLE
    assert "not on the menu" in t["reply"]
    assert "out of scope" not in t["reply"]


def test_bare_off_menu_dish_is_not_listed(chat):
    c = chat()
    t = c.say("ramen")
    assert t["status"] == Status.ORDER_NOT_AVAILABLE
    assert "not on the menu" in t["reply"]


def test_off_menu_dish_without_quantity_skips_how_many(chat):
    c = chat()
    t = c.say("I want sushi")
    assert t["status"] == Status.ORDER_NOT_AVAILABLE
    assert "How many" not in t["reply"]
    assert "not on the menu" in t["reply"]


def test_chit_chat_is_still_out_of_scope(chat):
    for text in ("tell me a joke", "What's the weather in Delhi today?"):
        t = chat().say(text)
        assert t["status"] == Status.OUT_OF_SCOPE, text


def test_diet_words_list_matching_dishes(chat):
    t = chat().say("vegetarian")
    assert t["status"] == Status.MENU_INQUIRY
    names = {c["name"] for c in t["menu_items"]}
    assert "Masala Dosa" in names and "Butter Chicken" not in names

    t = chat().say("non-veg")
    assert t["status"] == Status.MENU_INQUIRY
    names = {c["name"] for c in t["menu_items"]}
    assert "Butter Chicken" in names and "Masala Dosa" not in names

    t = chat().say("Non vegetarian food")
    assert {c["name"] for c in t["menu_items"]} == names


def test_eggitarian_shows_veg_dishes_when_no_egg_dishes(chat):
    t = chat().say("eggitarian")
    assert t["status"] == Status.MENU_INQUIRY
    assert "don't have egg dishes" in t["reply"]
    assert t["menu_items"] and all(c["veg"] for c in t["menu_items"])


def test_vague_request_asks_to_specify(chat):
    for text in ("something", "asdfgh", "hmm", "the usual stuff"):
        c = chat()
        t = c.say(text)
        assert t["status"] == Status.REQUEST_UNCLEAR, text
        assert "Cannot understand your request" in t["reply"]
        assert t["awaiting_input"] == "order"
        assert c.debug["order_failures"] == 0


def test_hungry_shows_the_whole_menu(chat):
    for text in ("I'm hungry", "so hungry", "I am starving", "feed me please"):
        t = chat().say(text)
        assert t["status"] == Status.MENU_INQUIRY, text
        assert t["reply"].startswith("Okay mate, let me help you here with our menu")
        assert len(t["menu_items"]) == 12


def test_greetings_are_welcomed_not_out_of_scope(chat):
    for text in ("Hey Octivia", "hello", "hi there!", "Good morning", "hey octivia how are you?"):
        c = chat()
        t = c.say(text)
        assert t["status"] == Status.GREETED, text
        assert "out of scope" not in t["reply"]
        assert t["awaiting_input"] == "order"
        assert c.debug["order_failures"] == 0


def test_greeting_with_an_order_still_orders(chat):
    t = chat().say("hey octivia, 2 masala dosa please")
    assert t["status"] == Status.SERVED or t["order"]["dish_name"] == "Masala Dosa"


def test_menu_word_shows_the_menu(chat):
    for text in ("Menu", "menu", "show me the menu", "what's on the menu?", "full menu please"):
        t = chat().say(text)
        assert t["status"] == Status.MENU_INQUIRY, text
        assert "out of scope" not in t["reply"]
        assert len(t["menu_items"]) == 12, text


def test_non_veg_spellings(chat):
    for text in ("No n veg", "n veg", "Non-Veg", "nonveg", "non vegetarian food"):
        t = chat().say(text)
        assert t["status"] == Status.MENU_INQUIRY, text
        names = {c["name"] for c in t["menu_items"]}
        assert names and all(not c["veg"] for c in t["menu_items"]), text


def test_diet_typos(chat):
    t = chat().say("vegeterian")
    assert t["status"] == Status.MENU_INQUIRY
    assert all(c["veg"] for c in t["menu_items"])
    t = chat().say("eggetarian")
    assert t["status"] == Status.MENU_INQUIRY


def test_menu_and_diet_work_at_decision_point(chat):
    c = chat()
    t = c.say("2 tacos")
    assert t["status"] == Status.ORDER_NOT_AVAILABLE
    t = c.say("menu")
    assert t["status"] == Status.MENU_INQUIRY
    assert len(t["menu_items"]) == 12
    t = c.say("No n veg")
    assert t["status"] == Status.MENU_INQUIRY
    assert all(not c_["veg"] for c_ in t["menu_items"])


def test_fuzzy_dish_names_are_matched(chat):
    for text, dish in (("2 chiken biriyani", "Chicken Biryani"), ("1 margarita", "Margherita Pizza"),
                       ("3 dosaa", "Masala Dosa"), ("I want 2 paneer buter masala", "Paneer Butter Masala")):
        t = chat().say(text)
        assert t["order"]["dish_name"] == dish, text
        assert t["status"] != Status.ORDER_NOT_AVAILABLE, text


def test_fuzzy_menu_question(chat):
    t = chat().say("do you have biriyani?")
    assert t["status"] == Status.MENU_INQUIRY
    assert [c["name"] for c in t["menu_items"]] == ["Chicken Biryani"]


def test_fuzzy_does_not_invent_dishes(chat):
    for text in ("2 samosa", "1 garlic bread", "chicken curry"):
        t = chat().say(text)
        assert t["status"] == Status.ORDER_NOT_AVAILABLE, text


def test_menu_typos_show_the_menu(chat):
    for text in ("menue", "mnu", "show me the meun"):
        t = chat().say(text)
        assert t["status"] == Status.MENU_INQUIRY, text
        assert len(t["menu_items"]) == 12, text
