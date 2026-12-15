@web
Feature: Signing in
  As a shopper
  I want to sign in with my account
  So that my orders are mine

  Background:
    Given I open the "login" page

  @smoke @risk-high @REQ-DEMO-01
  Scenario: A registered user signs in
    When I fill "Email" with "{valid email}"
    And I fill "Password" with "{valid password}"
    And I click "Sign in"
    Then I should see "Welcome, {valid email}"
    And "Password" should be hidden

  @regression @risk-high @REQ-DEMO-01
  Scenario Outline: Wrong or missing credentials are refused
    When I fill "Email" with "<email>"
    And I fill "Password" with "<password>"
    And I click "Sign in"
    Then "Login error" should contain "<error>"

    Examples:
      | email               | password     | error                   |
      | tester@example.com  | wrong-secret | Wrong email or password |
      |                     | anything     | Email is required       |
