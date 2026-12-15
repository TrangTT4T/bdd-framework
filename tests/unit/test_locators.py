import pytest

from bddkit.locators import LocatorError, LocatorMap, is_raw_web_selector, parse_mobile_selector


def test_lookup_by_platform_with_mobile_fallback() -> None:
    m = LocatorMap.from_mapping(
        {"Login": {"web": "#login", "mobile": "accessibility id=login"}, "Cart": "#cart", "Menu": {"ios": "id=m"}}
    )
    assert m.lookup("login", "web") == "#login"
    assert m.lookup("LOGIN ", "android") == "accessibility id=login"
    assert m.lookup("Cart", "web") == "#cart"
    assert m.lookup("Cart", "android") is None
    assert m.lookup("Menu", "ios") == "id=m"
    assert m.lookup("Menu", "android") is None
    assert m.lookup("Unknown", "web") is None


def test_bad_entries_are_refused() -> None:
    with pytest.raises(LocatorError, match="unknown keys"):
        LocatorMap.from_mapping({"x": {"desktop": "#x"}})
    with pytest.raises(LocatorError, match="must be a selector"):
        LocatorMap.from_mapping({"x": 3})


@pytest.mark.parametrize(
    ("target", "raw"),
    [
        ("#id", True),
        ("css=.a", True),
        ("//button", True),
        ("[data-test=x]", True),
        ("Sign in", False),
        ("Email", False),
    ],
)
def test_raw_web_selectors(target: str, raw: bool) -> None:
    assert is_raw_web_selector(target) is raw


def test_mobile_selectors() -> None:
    assert parse_mobile_selector("accessibility id=Login") == ("accessibility id", "Login")
    assert parse_mobile_selector("id=com.app:id/ok") == ("id", "com.app:id/ok")
    assert parse_mobile_selector("//android.widget.Button") == ("xpath", "//android.widget.Button")
    assert parse_mobile_selector("-android uiautomator=new UiSelector()") == (
        "-android uiautomator",
        "new UiSelector()",
    )
    assert parse_mobile_selector("Display") is None
