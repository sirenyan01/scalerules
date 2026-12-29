// Copyright (c) 2026 ScaleRules contributors
// SPDX-License-Identifier: BSD-3-Clause
package com.tailscale.ipn.rules

import android.content.Context
import com.tailscale.ipn.App
import com.tailscale.ipn.R
import com.tailscale.ipn.ui.localapi.Client
import com.tailscale.ipn.ui.localapi.PingResultHandler
import com.tailscale.ipn.ui.model.Health
import com.tailscale.ipn.ui.model.Ipn
import com.tailscale.ipn.ui.model.Tailcfg
import com.tailscale.ipn.ui.notifier.Notifier
import kotlin.coroutines.resume
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withTimeoutOrNull

/** Observes the existing IPN bus. Timers and probes run only during a failover incident. */
class ExitNodeFailoverMonitor(
    private val context: Context,
    private val store: RulesStore,
    private val scope: CoroutineScope,
) {
  private val ready = MutableStateFlow(false)
  private val config = MutableStateFlow(store.failover())
  private var job: Job? = null
  private var dnsJob: Job? = null

  private data class Snapshot(
      val config: ExitNodeFailoverConfig,
      val controlURL: String?,
      val selfID: String?,
      val selectedID: String?,
      val online: Map<String, Boolean?>,
      val eligible: Set<String>,
      val running: Boolean,
      val names: Map<String, String>,
      val warnings: Set<String>,
      val policyForced: Boolean,
  ) {
    val suspectActive: Boolean
      get() = online[selectedID] == false || warnings.isNotEmpty()

    val candidates: List<String>
      get() =
          PriorityFailoverPolicy.candidates(
              config,
              selectedID,
              online,
              controlURL,
              selfID,
              running && !policyForced,
              suspectActive,
          )
  }

  fun refresh(available: Boolean) {
    val updated = store.failover()
    if (!available || updated != config.value) dnsJob?.cancel()
    config.value = updated
    ready.value = available
  }

  private fun snapshot(): Snapshot {
    val cfg = config.value
    val map = Notifier.netmap.value
    val prefs = Notifier.prefs.value
    // An offline peer can lose its advertised routes. Keep its online state visible.
    val peers = map?.Peers.orEmpty()
    val vpnActive = App.get().confirmedVpnActive.value
    val selected = prefs?.activeExitNodeID
    val currentPeer = selected?.let { findFailoverPeer(peers, it) }
    val health = Notifier.health.value?.Warnings.orEmpty().values.filterNotNull()
    val currentWarnings = health.filter { matchesFailoverWarning(it, selected, currentPeer) }
    return Snapshot(
        cfg,
        prefs?.ControlURL,
        map?.SelfNode?.StableID,
        prefs?.activeExitNodeID,
        cfg.priorityIDs.associateWith { findFailoverPeer(peers, it)?.Online },
        cfg.priorityIDs.filter { findFailoverPeer(peers, it)?.isExitNode == true }.toSet(),
        ready.value &&
            prefs?.WantRunning == true &&
            Notifier.state.value == Ipn.State.Running &&
            vpnActive,
        cfg.priorityIDs.associateWith { findFailoverPeer(peers, it)?.displayName ?: it },
        currentWarnings.map { it.WarnableCode }.toSet(),
        currentWarnings.any { it.Args?.get("exit-node-policy-forced") == "true" },
    )
  }

  fun start() {
    if (job != null) return
    job = scope.launch {
      val health = Notifier.health
      val states = combine(Notifier.netmap, Notifier.prefs, Notifier.state) { _, _, _ -> Unit }
      val engine = combine(states, health) { _, _ -> Unit }
      combine(engine, App.get().confirmedVpnActive, config, ready) { _, _, _, _ ->
            snapshot()
          }
          .distinctUntilChanged()
          .collectLatest { initial ->
            val matchingProfile =
                initial.config.controlURL == initial.controlURL &&
                    initial.config.selfID == initial.selfID
            if (initial.config.valid && matchingProfile) {
              val selectedName = initial.names[initial.selectedID] ?: initial.selectedID.orEmpty()
              for (id in initial.config.priorityIDs) {
                val status =
                    when (initial.online[id]) {
                      true -> R.string.sr_failover_online
                      false -> R.string.sr_failover_offline
                      null -> R.string.sr_failover_unknown
                    }
                val active =
                    if (id == initial.selectedID) context.getString(R.string.sr_failover_active)
                    else ""
                log(
                    context.getString(
                        R.string.sr_failover_node_status,
                        initial.names[id] ?: id,
                        context.getString(status),
                        active,
                    ),
                )
              }
              for (code in initial.warnings) {
                val reason =
                    when (code) {
                      "mapresponse-timeout",
                      "not-in-map-poll" -> R.string.sr_failover_control_warning
                      else -> R.string.sr_failover_peer_warning
                    }
                log(context.getString(reason, selectedName))
              }
            }
            if (initial.candidates.isEmpty()) return@collectLatest
            delay(initial.config.graceSeconds * 1000L)
            while (currentCoroutineContext().isActive && snapshot() == initial) {
              val confirmation =
                  PriorityFailoverConfirmation(
                      probe = { id ->
                        if (
                            id == initial.selectedID &&
                                "exit-node-unavailable" in initial.warnings &&
                                id !in initial.eligible
                        ) {
                          val name = initial.names[id] ?: id
                          log(context.getString(R.string.sr_failover_no_routes, name))
                          false
                        } else {
                          peer(id)?.let { probe(it, initial.warnings.isNotEmpty()) } ?: false
                        }
                      },
                      wait = { delay(it) },
                  )
              val targetID =
                  confirmation.target(
                      initial.config,
                      initial.selectedID ?: return@collectLatest,
                      initial.suspectActive,
                      initial.candidates.filter {
                        it in initial.eligible &&
                            (initial.online[it] == true ||
                                (initial.warnings.isNotEmpty() && initial.online[it] == null))
                      },
                  )
              if (targetID == null && initial.suspectActive) {
                log(
                    context.getString(
                        R.string.sr_failover_no_switch,
                        initial.names[initial.selectedID] ?: initial.selectedID.orEmpty(),
                    ),
                )
              }
              if (targetID != null && snapshot() == initial) {
                // The destination must still offer exit routes when the switch is issued.
                peer(targetID)?.takeIf { it.isExitNode }?.let { switchTo(it, initial) }
              }
              // Retry only while an incident remains unresolved, never in the healthy steady
              // state.
              delay(initial.config.graceSeconds * 1000L)
            }
          }
    }
  }

  private fun log(message: String) = store.log(message, JournalCategory.FAILOVER)

  private fun peer(id: String): Tailcfg.Node? =
      findFailoverPeer(Notifier.netmap.value?.Peers.orEmpty(), id)

  private suspend fun probe(peer: Tailcfg.Node, throughTunnel: Boolean): Boolean {
    val reachable =
        withTimeoutOrNull(6000) {
          val requestScope = CoroutineScope(currentCoroutineContext())
          suspendCancellableCoroutine<Boolean> { continuation ->
            val client = Client(requestScope)
            val callback: PingResultHandler = {
              if (continuation.isActive) {
                continuation.resume(it.getOrNull()?.Err?.isEmpty() == true)
              }
            }
            if (throughTunnel) client.pingThroughTunnel(peer, callback)
            else client.ping(peer, callback)
          }
        } == true
    log(
        context.getString(
            if (reachable) R.string.sr_failover_probe_ok else R.string.sr_failover_probe_failed,
            peer.displayName,
        ),
    )
    return reachable
  }

  private fun switchTo(peer: Tailcfg.Node, initial: Snapshot) {
    if (snapshot() != initial) return
    val prefs = Ipn.MaskedPrefs()
    prefs.ExitNodeID = peer.StableID
    Client(scope).editPrefs(prefs) { result ->
      // The resulting preference event cancels the confirmation collector. Keep the
      // acknowledgement in the service scope so successful switches are still journaled.
      log(
          context.getString(
              if (result.isSuccess) R.string.sr_failover_switched else R.string.sr_failover_failed,
              peer.displayName,
          ),
      )
      if (result.isSuccess) checkDNSAfterSwitch(peer.StableID, peer.displayName, initial)
    }
  }

  private fun checkDNSAfterSwitch(targetID: String, targetName: String, initial: Snapshot) {
    dnsJob?.cancel()
    dnsJob = scope.launch {
      fun current(): Boolean {
        val now = snapshot()
        return now.running &&
            now.config == initial.config &&
            now.controlURL == initial.controlURL &&
            now.selfID == initial.selfID &&
            now.selectedID == targetID
      }
      // Wait for the selected-node event, rather than assuming preference acknowledgement
      // means the new DNS configuration is already applied.
      val applied =
          withTimeoutOrNull(10000) {
            Notifier.prefs.first { it?.activeExitNodeID == targetID }
            true
          } == true
      if (!applied) return@launch
      // Give the applied exit-node/DNS configuration time to settle. Never reconnect the VPN.
      delay(2000)
      repeat(3) { attempt ->
        if (!current()) return@launch
        val available =
            withTimeoutOrNull(6000) {
              val requestScope = CoroutineScope(currentCoroutineContext())
              suspendCancellableCoroutine<Boolean> { continuation ->
                Client(requestScope).checkDNS { result ->
                  if (continuation.isActive)
                      continuation.resume(result.getOrNull()?.available == true)
                }
              }
            } == true
        if (!current()) return@launch
        log(
            context.getString(
                if (available) R.string.sr_failover_dns_ok else R.string.sr_failover_dns_failed,
                targetName,
            ),
        )
        if (available) return@launch
        if (attempt < 2) delay(5000)
      }
    }
  }

  fun stop() {
    ready.value = false
    job?.cancel()
    job = null
    dnsJob?.cancel()
    dnsJob = null
  }
}

/** Monitoring an offline node must not depend on its current route advertisement. */
internal fun findFailoverPeer(peers: List<Tailcfg.Node>, id: String): Tailcfg.Node? = peers.find {
  it.StableID == id
}

/** A coordination warning is a reason to probe, not proof that an exit node is offline. */
internal fun matchesFailoverWarning(
    warning: Health.UnhealthyState,
    selectedID: String?,
    peer: Tailcfg.Node?,
): Boolean =
    when (warning.WarnableCode) {
      "mapresponse-timeout",
      "not-in-map-poll" -> true
      "exit-node-unresponsive",
      "exit-node-unavailable" -> {
        val name = warning.Args?.get("exit-node-name")?.trimEnd('.')
        selectedID != null &&
            (name.isNullOrBlank() ||
                name == selectedID ||
                name == peer?.displayName?.trimEnd('.') ||
                name == peer?.nameWithoutTrailingDot ||
                name == peer?.Hostinfo?.Hostname)
      }
      else -> false
    }
