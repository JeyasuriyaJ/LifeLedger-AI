package app.lifeledger;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import com.fasterxml.jackson.databind.ObjectMapper;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class PaymentServiceTest {
    @Test
    void replayReturnsSavedPaymentAndChangedPayloadConflicts() {
        var db = mock(JdbcTemplate.class);
        var records = mock(Records.class);
        var audit = mock(Audit.class);
        var user = UUID.randomUUID();
        var payment = UUID.randomUUID();
        var obligation = UUID.randomUUID();
        var date = LocalDate.of(2026, 11, 28);
        var saved = new java.util.HashMap<String, Object>(Map.of(
            "id", payment, "amount", "2000.0000", "currency", "INR",
            "paymentDate", date, "obligationId", obligation));
        var payload = new ObjectMapper().createObjectNode()
            .put("amount", new BigDecimal("2000.00").toPlainString())
            .put("currency", "INR").put("paymentDate", date.toString())
            .put("obligationId", obligation.toString());
        when(db.queryForList("select id from payments where owner_user_id=? and idempotency_key=?",
            UUID.class, user, "key")).thenReturn(List.of(payment));
        when(records.get(Catalog.PAYMENTS, user, payment, false)).thenReturn(saved);
        var service = new PaymentService(records, db, audit);

        assertEquals(saved, service.create(user, "key", payload));
        payload.put("amount", "2001");
        assertEquals("IDEMPOTENCY_CONFLICT",
            assertThrows(Api.Failure.class, () -> service.create(user, "key", payload)).code);
        verifyNoInteractions(audit);
    }
}
