// Copyright (c) 2026 ScaleRules contributors
// SPDX-License-Identifier: BSD-3-Clause
package com.tailscale.ipn.rules

import com.tailscale.ipn.ui.model.Health
import com.tailscale.ipn.ui.model.Tailcfg
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class FailoverHealthWarningTest {
  private val primary = Tailcfg.Node(StableID = "home", Name = "tailscale.example.")
  private val backup = Tailcfg.Node(StableID = "home2", Name = "tailscale2.example.")

  private fun warning(code: String, name: String? = null) =
      Health.UnhealthyState(
          WarnableCode = code,
          Severity = Health.Severity.medium,
          Title = "",
          Text = "",
          Args = name?.let { mapOf("exit-node-name" to it) },
      )

  @Test
  fun coordinationWarningIsRelevantButDnsWarningIsNotNodeSpecific() {
    assertTrue(matchesFailoverWarning(warning("mapresponse-timeout"), "home", primary))
    assertFalse(matchesFailoverWarning(warning("dns-forward-failing"), "home", primary))
  }

  @Test
  fun warningForPreviousNodeDoesNotTriggerFailoverOfNewNode() {
    val warning = warning("exit-node-unresponsive", "tailscale.example")
    assertTrue(matchesFailoverWarning(warning, "home", primary))
    assertFalse(matchesFailoverWarning(warning, "home2", backup))
  }
}
