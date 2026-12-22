package dev.sterling.aegis
import org.junit.Assert.assertEquals
import org.junit.Test
class OrbStateTest {
    @Test fun offlineWins() = assertEquals(OrbState.OFFLINE, orbStateFor(true, true, true, true, false))
    @Test fun busyIsThinking() = assertEquals(OrbState.THINKING, orbStateFor(true, true, false, false, true))
    @Test fun listening() = assertEquals(OrbState.LISTENING, orbStateFor(true, false, true, false, true))
    @Test fun idle() = assertEquals(OrbState.IDLE, orbStateFor(false, false, false, false, true))
}
