@web
Feature: Finding flights
  As a traveller
  I want to see the flights between two cities
  So that I can choose one

  Background:
    Given I open the home page

  @smoke @risk-high @REQ-BLAZE-01
  Scenario Outline: Flights are listed for a route
    When I select "<from>" from "Departure city"
    And I select "<to>" from "Destination city"
    And I click "Find Flights"
    Then I should see "Flights from <from> to <to>:"
    And there should be 5 "Flight row"
    And the URL should contain "reserve.php"

    Examples:
      | from   | to     |
      | Paris  | Rome   |
      | Boston | London |

  # @not-webkit: the site has no <meta name="viewport">, so a phone shows it zoomed out and
  # Playwright's WebKit touch emulation misses the button (CI, Dec 2026). Covered on Chromium
  # (Pixel 7) instead; re-check on WebKit after a Playwright upgrade.
  @smoke @risk-medium @REQ-BLAZE-05 @phone @not-webkit
  Scenario: Searching by touch on a phone
    When I select "Portland" from "Departure city"
    And I tap "Find Flights"
    Then I should see "Flights from Portland to"
