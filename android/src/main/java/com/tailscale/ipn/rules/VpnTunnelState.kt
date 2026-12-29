// Copyright (c) 2026 ScaleRules contributors
// SPDX-License-Identifier: BSD-3-Clause
package com.tailscale.ipn.rules

import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.os.Build
import android.os.Process
import com.tailscale.ipn.util.TSLog
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.callbackFlow

/** Observe the system VPN separately from Tailscale's own TUN status. */
internal fun observeAndroidVpn(connectivity: ConnectivityManager) = callbackFlow {
  val networks = mutableSetOf<Network>()
  val callback =
      object : ConnectivityManager.NetworkCallback() {
        override fun onCapabilitiesChanged(network: Network, capabilities: NetworkCapabilities) {
          val ownVpn =
              capabilities.hasTransport(NetworkCapabilities.TRANSPORT_VPN) &&
                  (Build.VERSION.SDK_INT < 30 || capabilities.ownerUid == Process.myUid())
          if (ownVpn) networks.add(network) else networks.remove(network)
          trySend(networks.isNotEmpty())
        }

        override fun onLost(network: Network) {
          networks.remove(network)
          trySend(networks.isNotEmpty())
        }
      }
  trySend(false)
  try {
    connectivity.registerNetworkCallback(
        NetworkRequest.Builder()
            .removeCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN)
            .removeCapability(NetworkCapabilities.NET_CAPABILITY_NOT_RESTRICTED)
            .removeCapability(NetworkCapabilities.NET_CAPABILITY_TRUSTED)
            .addTransportType(NetworkCapabilities.TRANSPORT_VPN)
            .build(),
        callback,
    )
  } catch (e: RuntimeException) {
    TSLog.e("VpnTunnelState", "Cannot observe Android VPN: ${e.javaClass.simpleName}")
    close()
    return@callbackFlow
  }
  awaitClose { connectivity.unregisterNetworkCallback(callback) }
}

internal fun canRetryVpn(
    action: RuleAction,
    online: Boolean,
    confirmed: Boolean,
    attempts: Int,
    explicitlyStopped: Boolean,
): Boolean =
    action == RuleAction.CONNECT && online && !confirmed && attempts < 3 && !explicitlyStopped
