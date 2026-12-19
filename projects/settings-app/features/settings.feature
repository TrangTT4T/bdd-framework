@mobile-app
Feature: System settings (native app)
  The same generic steps as on the web: tap, should see, go back.

  @smoke @risk-medium @REQ-APP-01
  Scenario: The settings list is shown
    Then "Settings list" should be visible

  @smoke @risk-medium @REQ-APP-01 @android
  Scenario: Android lists its main sections
    Then I should see "Network & internet"
    And I should see "Connected devices"

  @regression @risk-medium @REQ-APP-02 @android
  Scenario: Opening Display and going back
    # "Display" is below the fold on a small emulator screen (320x640): scroll first.
    When I scroll to "Display"
    And I tap "Display"
    Then I should see "Brightness level"
    # Going back keeps the list's scroll position: check the list and the item we came from.
    When I go back
    Then "Settings list" should be visible
    And I should see "Display"

  @regression @risk-medium @REQ-APP-02 @ios
  Scenario: Opening General and going back
    When I tap "General"
    Then I should see "About"
    When I go back
    Then "Settings list" should be visible
