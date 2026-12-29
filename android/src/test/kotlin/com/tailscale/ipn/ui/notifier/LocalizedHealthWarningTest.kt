// Copyright (c) 2026 ScaleRules contributors
// SPDX-License-Identifier: BSD-3-Clause
package com.tailscale.ipn.ui.notifier

import android.content.Context
import com.tailscale.ipn.R
import com.tailscale.ipn.ui.model.Health
import org.junit.Assert.assertEquals
import org.junit.Test
import org.mockito.Mockito.mock
import org.mockito.Mockito.`when`

class LocalizedHealthWarningTest {
  @Test
  fun networkMapTimeoutUsesResourcesAndRetainsOriginalDiagnostic() {
    val context = mock(Context::class.java)
    val warning =
        Health.UnhealthyState(
            WarnableCode = "mapresponse-timeout",
            Severity = Health.Severity.medium,
            Title = "Network map response timeout",
            Text = "Original backend diagnostic",
            Args = mapOf("duration" to "2m10s"),
        )
    `when`(context.getString(R.string.sr_health_map_timeout_title)).thenReturn("Lokaler Titel")
    `when`(context.getString(R.string.sr_health_map_timeout_duration, "2m10s"))
        .thenReturn("Lokaler Text")
    assertEquals("Lokaler Titel" to "Lokaler Text", localizedHealthWarning(context, warning))
    assertEquals(
        "mapresponse-timeout: Network map response timeout\nOriginal backend diagnostic",
        warning.clipboardText,
    )
  }
}
