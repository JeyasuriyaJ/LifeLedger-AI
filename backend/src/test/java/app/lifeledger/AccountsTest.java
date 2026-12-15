package app.lifeledger;

import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class AccountsTest {
    @Test
    void refreshAndLogoutRequireSessionBoundCsrf() {
        var accounts = new Accounts(null, new Security().passwordEncoder(), null, null);
        var raw = "test-refresh-token";
        assertDoesNotThrow(() -> accounts.csrf(raw, Accounts.hash("csrf:" + raw)));
        for (var invalid : new String[]{null, "incorrect"}) {
            assertEquals(403, assertThrows(Api.Failure.class,
                () -> accounts.csrf(raw, invalid)).status);
        }
    }
}

