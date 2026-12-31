// Copyright (c) Tailscale Inc & AUTHORS
// SPDX-License-Identifier: BSD-3-Clause

package com.tailscale.ipn.ui.util

import android.net.Uri
import androidx.compose.runtime.Composable
import androidx.compose.ui.res.stringResource
import com.tailscale.ipn.R

/** Converts a SAF URI string to a more human-friendly folder display name. */
@Composable
fun friendlyDirName(uriStr: String): String {
  val uri = Uri.parse(uriStr)
  val segment = uri.lastPathSegment ?: return uriStr

  return when {
    segment.startsWith("primary:") ->
        stringResource(R.string.sr_internal_storage_path, segment.removePrefix("primary:"))
    segment.contains(":") -> {
      val folder = segment.substringAfter(":")
      stringResource(R.string.sr_sd_card_path, folder)
    }
    else -> segment
  }
}
