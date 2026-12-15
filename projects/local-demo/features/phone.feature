@web @phone
Feature: Shopping on a phone
  The phone tag runs these scenarios in a phone-sized touch screen, whatever --browser is.
  For a real device profile use --device "Pixel 7" / "iPhone 15" on the whole run.

  @smoke @risk-medium @REQ-DEMO-04
  Scenario: Adding to the cart by touch on a narrow screen
    Given I open the "products" page
    When I tap the 1st "Add to cart"
    Then "Cart badge" should show "Cart (1)"
    And the page should fit the screen without sideways scrolling
