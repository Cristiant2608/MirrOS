package com.mirros.android.backend

import kotlinx.coroutines.runBlocking
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.Assert.*
import org.junit.Test

class MirrosApiClientTest {
    @Test fun httpErrorIsNotReportedAsSuccessfulButtonPress() = runBlocking {
        MockWebServer().use { server ->
            server.start()
            server.enqueue(MockResponse().setResponseCode(500).setBody("{\"status\":\"error\"}"))
            val client = MirrosApiClient(server.port)
            assertFalse(client.sendButton("home"))
            assertEquals("/button", server.takeRequest().path)
        }
    }

    @Test fun successfulPlainTextResponseIsAccepted() = runBlocking {
        MockWebServer().use { server ->
            server.start()
            server.enqueue(MockResponse().setBody("ok"))
            assertTrue(MirrosApiClient(server.port).sendButton("home"))
        }
    }
}
