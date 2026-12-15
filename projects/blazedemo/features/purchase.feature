@web
Feature: Buying a flight

  Background:
    Given I open the home page
    And I select "Paris" from "Departure city"
    And I select "Rome" from "Destination city"
    And I click "Find Flights"

  @smoke @risk-high @REQ-BLAZE-02
  Scenario: Buying a flight with generic steps only
    When I click the 2nd "Choose This Flight"
    And I fill in the form:
      | field              | value             |
      | Name               | {random name}     |
      | Address            | 1 Test Street     |
      | City               | {passenger city}  |
      | Zip Code           | 10000             |
      | Card Type          | American Express  |
      | Credit Card Number | {test card}       |
      | Name on Card       | {random name}     |
    And I check "Remember me"
    And I click "Purchase Flight"
    Then the title should be "BlazeDemo Confirmation"
    And I should see "Thank you for your purchase today!"

  @regression @risk-high @REQ-BLAZE-03
  Scenario: The total cost is the price plus the fees
    When I choose the cheapest flight
    Then the total cost is the price plus the fees

  @regression @risk-high @REQ-BLAZE-03 @defect-BLAZE-1
  Scenario: The purchase page shows the price of the chosen flight
    When I choose the cheapest flight
    Then the purchase page shows the price of the chosen flight

  @regression @risk-high @REQ-BLAZE-04 @defect-BLAZE-2
  Scenario: The confirmed amount is the total cost
    When I choose the cheapest flight
    And I buy it with the test card
    Then the confirmed amount is the total cost
