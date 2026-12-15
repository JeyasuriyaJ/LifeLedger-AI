package app.lifeledger;

import java.time.Clock;
import java.time.Instant;
import java.util.UUID;
import java.util.stream.IntStream;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class WriteRateLimitsTest {
    @Test
    void independentOwnersAndNextMinuteReset(){
        var clock=mock(Clock.class);
        when(clock.instant()).thenReturn(Instant.parse("2026-12-08T02:01:59Z"));
        var window=new WriteRateLimits.MinuteWindow(1,clock);
        var first=UUID.randomUUID();
        assertEquals(0,window.retryAfter(first));
        assertEquals(1,window.retryAfter(first));
        assertEquals(0,window.retryAfter(UUID.randomUUID()));
        when(clock.instant()).thenReturn(Instant.parse("2026-12-08T02:02:00Z"));
        assertEquals(0,window.retryAfter(first));
        assertEquals(60,window.retryAfter(first));
    }

    @Test
    void simultaneousWritesShareOneBudget(){
        var clock=Clock.fixed(Instant.parse("2026-12-08T02:01:10Z"),java.time.ZoneOffset.UTC);
        var window=new WriteRateLimits.MinuteWindow(3,clock);
        var owner=UUID.randomUUID();
        long allowed=IntStream.range(0,16).parallel().filter(i->window.retryAfter(owner)==0).count();
        assertEquals(3,allowed);
    }
}
