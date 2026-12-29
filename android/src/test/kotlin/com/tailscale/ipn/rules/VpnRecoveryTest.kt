// Copyright (c) 2026 ScaleRules contributors
// SPDX-License-Identifier: BSD-3-Clause
package com.tailscale.ipn.rules

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class VpnRecoveryTest {
  @Test
  fun retriesMissingTunnelOnlyWhileRequested() {
    assertTrue(canRetryVpn(RuleAction.CONNECT, true, false, 1, false))
    assertFalse(canRetryVpn(RuleAction.CONNECT, true, true, 1, false))
    assertFalse(canRetryVpn(RuleAction.CONNECT, false, false, 1, false))
    assertFalse(canRetryVpn(RuleAction.CONNECT, true, false, 3, false))
    assertFalse(canRetryVpn(RuleAction.CONNECT, true, false, 1, true))
    assertFalse(canRetryVpn(RuleAction.DISCONNECT, true, false, 0, false))
    assertFalse(canRetryVpn(RuleAction.KEEP, true, false, 0, false))
  }
}
