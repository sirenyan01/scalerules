// Copyright (c) 2026 ScaleRules contributors
// SPDX-License-Identifier: BSD-3-Clause
package com.tailscale.ipn.ui.notifier

import android.content.Context
import android.text.format.DateFormat
import com.tailscale.ipn.R
import com.tailscale.ipn.ui.model.Health
import java.text.DateFormat as LocalizedDateFormat
import java.time.Instant
import java.time.format.DateTimeParseException
import java.util.Date

/** Localize known codes at display time; retain original diagnostics for copying. */
fun localizedHealthWarning(context: Context, warning: Health.UnhealthyState): Pair<String, String> =
    when (warning.WarnableCode) {
      "dns-forward-failing" ->
          context.getString(R.string.sr_dns_unavailable_title) to
              context.getString(R.string.sr_dns_unavailable_text)
      "exit-node-unresponsive" ->
          context.getString(R.string.sr_exit_node_unresponsive_title) to
              exitNodeUnresponsiveText(context, warning.Args)
      "mapresponse-timeout" ->
          context.getString(R.string.sr_health_map_timeout_title) to
              mapTimeoutText(context, warning.Args)
      "exit-node-unavailable" ->
          context.getString(R.string.sr_health_exit_unavailable_title) to
              exitNodeUnavailableText(context, warning.Args)
      "network-status" ->
          context.getString(R.string.sr_health_network_down_title) to
              context.getString(R.string.sr_health_network_down_text)
      "not-in-map-poll" ->
          context.getString(R.string.sr_health_out_of_sync_title) to
              context.getString(R.string.sr_health_out_of_sync_text)
      "no-derp-home" ->
          context.getString(R.string.sr_health_derp_home_title) to
              context.getString(R.string.sr_health_derp_home_text)
      "no-derp-connection" ->
          context.getString(R.string.sr_health_derp_connection_title) to
              context.getString(R.string.sr_health_derp_connection_text)
      "derp-timed-out" ->
          context.getString(R.string.sr_health_derp_timeout_title) to
              context.getString(R.string.sr_health_derp_timeout_text)
      "derp-region-error" ->
          context.getString(R.string.sr_health_derp_error_title) to
              context.getString(R.string.sr_health_derp_error_text)
      "no-udp4-bind" ->
          context.getString(R.string.sr_health_udp_title) to
              context.getString(R.string.sr_health_udp_text)
      "tls-connection-failed" ->
          context.getString(R.string.sr_health_tls_title) to
              context.getString(R.string.sr_health_tls_text)
      "magicsock-receive-func-error" ->
          context.getString(R.string.sr_health_magicsock_title) to
              context.getString(R.string.sr_health_magicsock_text)
      "local-log-config-error" ->
          context.getString(R.string.sr_health_log_title) to
              context.getString(R.string.sr_health_log_text)
      "apply-disk-config" ->
          context.getString(R.string.sr_health_config_title) to
              context.getString(R.string.sr_health_config_text)
      "login-state" ->
          context.getString(R.string.sr_health_login_title) to
              context.getString(R.string.sr_health_login_text)
      "warming-up" ->
          context.getString(R.string.sr_health_starting_title) to
              context.getString(R.string.sr_health_starting_text)
      "wantrunning-false" ->
          context.getString(R.string.sr_health_stopped_title) to
              context.getString(R.string.sr_health_stopped_text)
      "is-using-unstable-version" ->
          context.getString(R.string.sr_health_unstable_title) to
              context.getString(R.string.sr_health_unstable_text)
      "update-available" ->
          context.getString(R.string.sr_health_update_title) to
              context.getString(R.string.sr_health_update_text)
      "security-update-available" ->
          context.getString(R.string.sr_health_security_update_title) to
              context.getString(R.string.sr_health_security_update_text)
      "ip-forwarding-off" ->
          context.getString(R.string.sr_health_forwarding_title) to
              context.getString(R.string.sr_health_forwarding_text)
      "node-removed" ->
          context.getString(R.string.sr_health_removed_title) to
              context.getString(R.string.sr_health_removed_text)
      "tls-cert-pending" ->
          context.getString(R.string.sr_health_cert_pending_title) to
              context.getString(R.string.sr_health_cert_pending_text)
      else ->
          if (context.resources.configuration.locales[0].language == "de") {
            context.getString(R.string.sr_health_unknown_title) to
                context.getString(R.string.sr_health_unknown_text, warning.WarnableCode)
          } else warning.Title to warning.Text
    }

private fun exitNodeUnresponsiveText(context: Context, args: Map<String, String>?): String {
  val name = args?.get("exit-node-name")?.takeIf { it.isNotBlank() }
  val lastResponse =
      args?.get("last-response-time")?.let { timestamp ->
        try {
          Date.from(Instant.parse(timestamp))
        } catch (_: DateTimeParseException) {
          null
        }
      }

  return when {
    name == null -> context.getString(R.string.sr_exit_node_unresponsive_text)
    lastResponse == null -> context.getString(R.string.sr_exit_node_unresponsive_named_text, name)
    else ->
        context.getString(
            R.string.sr_exit_node_unresponsive_since_text,
            name,
            LocalizedDateFormat.getDateInstance(
                    LocalizedDateFormat.MEDIUM,
                    context.resources.configuration.locales[0],
                )
                .format(lastResponse),
            DateFormat.getTimeFormat(context).format(lastResponse),
        )
  }
}

private fun exitNodeUnavailableText(context: Context, args: Map<String, String>?): String {
  val name = args?.get("exit-node-name")?.takeIf { it.isNotBlank() }
  val subject = name ?: context.getString(R.string.sr_health_selected_exit)
  val reason =
      when (args?.get("exit-node-reason")) {
        "no-exit-routes" -> context.getString(R.string.sr_health_exit_no_routes, subject)
        "not-in-tailnet" -> context.getString(R.string.sr_health_exit_not_in_tailnet, subject)
        "not-yet-selected" -> context.getString(R.string.sr_health_exit_not_selected)
        else -> context.getString(R.string.sr_health_exit_unavailable_text, subject)
      }
  val advice =
      if (args?.get("exit-node-policy-forced") == "true")
          context.getString(R.string.sr_health_exit_policy)
      else context.getString(R.string.sr_health_exit_choose)
  return context.getString(R.string.sr_health_exit_details, reason, advice)
}

private fun mapTimeoutText(context: Context, args: Map<String, String>?): String {
  val duration = args?.get("duration")?.takeIf { it.isNotBlank() }
  return if (duration == null) context.getString(R.string.sr_health_map_timeout_text)
  else context.getString(R.string.sr_health_map_timeout_duration, duration)
}
