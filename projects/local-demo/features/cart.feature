Feature: Shopping cart
  Products come from an API after a delay: every step must wait without fixed sleeps.

  Background:
    Given I open the "products" page

  @smoke @risk-high @REQ-DEMO-02
  Scenario: Adding two products updates the badge and the total
    # An added product's button turns into "Added", so the next "1st Add to cart" is the next product.
    When I click the 1st "Add to cart"
    And I click the 1st "Add to cart"
    Then "Added" should be visible
    And "Cart badge" should show "Cart (2)"
    And "Total" should show "$32.50"
    And there should be 3 "Product card"

  @regression @risk-high @REQ-DEMO-02
  Scenario: The total equals the price shown on the product
    When I remember the text of the 3rd "Product price" as "bag price"
    And I click the 3rd "Add to cart"
    Then "Total" should show "{bag price}"
    And the URL should contain "products"
    And the title should contain "Products"

  @regression @risk-high @REQ-DEMO-02 @defect-DEMO-1
  Scenario: The cart badge survives a reload
    When I click the 1st "Add to cart"
    And I reload the page
    Then "Cart badge" should show "Cart (1)"
