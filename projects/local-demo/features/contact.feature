@web
Feature: Contact form

  @regression @risk-medium @REQ-DEMO-03
  Scenario: Sending a support question with a subscription
    Given I open the "contact" page
    Then "Send" should be disabled
    When I fill in the form:
      | field     | value                 |
      | Your name | {random name}         |
      | Topic     | Support               |
      | Message   | Where is my order?    |
    And I check "Subscribe to newsletter"
    And I click "Send"
    Then I should see "Thanks, {random name}! We will answer your Support question. You are subscribed."

  @regression @risk-medium @REQ-DEMO-03 @manual
  Scenario: The answer arrives by e-mail within one working day
    Given I open the "contact" page
