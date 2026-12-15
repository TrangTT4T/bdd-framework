@web
Feature: Shopping without writing any code
  Every step here is a generic bddkit step; elements are found by their visible text.

  @smoke @risk-medium @REQ-SHOP-01
  Scenario: The home page lists products with prices
    Given I open the home page
    Then I should see "Grey jacket"
    And I should see "£55.00"
    And I should see "Noir jacket"

  @regression @risk-medium @REQ-SHOP-01
  Scenario: A product page agrees with the catalogue
    Given I open the home page
    When I click "Grey jacket"
    Then the title should contain "Grey jacket"
    And I should see "£55.00"

  @smoke @risk-high @REQ-SHOP-02
  Scenario: Adding a product to the cart
    Given I open the "grey jacket" page
    When I click "Add To Cart"
    Then the URL should contain "/cart"
    And I should see "My Cart (1)"
    And I should see "Total £55.00"
