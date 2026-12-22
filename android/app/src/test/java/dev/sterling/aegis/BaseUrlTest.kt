package dev.sterling.aegis
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
class BaseUrlTest {
    @Test fun valid() {
        assertTrue(validBaseUrl("http://127.0.0.1:8000"))
        assertTrue(validBaseUrl("https://api.example.com"))
    }
    @Test fun halfTypedOrCorruptNeverValid() {
        // Regression: these used to throw in ApiClient init during composition,
        // and the saved pref crash-looped every relaunch.
        assertFalse(validBaseUrl("h")); assertFalse(validBaseUrl("http://"))
        assertFalse(validBaseUrl("")); assertFalse(validBaseUrl("http://192.168.1.5:8000"))
        assertFalse(validBaseUrl("not a url"))
    }
}
