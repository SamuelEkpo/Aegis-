package dev.sterling.aegis
/** Locked-design orb states. Pure logic, unit-tested. */
enum class OrbState { IDLE, LISTENING, THINKING, SPEAKING, SUCCESS, ERROR, OFFLINE }
fun orbStateFor(loggedIn: Boolean, busy: Boolean, listening: Boolean, error: Boolean, online: Boolean): OrbState = when {
    !online -> OrbState.OFFLINE
    error -> OrbState.ERROR
    busy -> OrbState.THINKING
    listening -> OrbState.LISTENING
    else -> OrbState.IDLE
}
