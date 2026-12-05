"use client";

import { Box, Tooltip } from "@mui/material";
import { Camera, Globe, Mail, MessageCircle, MessagesSquare, QrCode, Send } from "lucide-react";
import { CHANNEL_TYPE_META, type ChannelTipo } from "../types";

interface ChannelIconProps {
  tipo: string;
  size?: number;
  withBadge?: boolean;
}

export function ChannelIcon({ tipo, size = 16, withBadge = false }: ChannelIconProps) {
  const safeTipo = (tipo in CHANNEL_TYPE_META ? tipo : "webchat") as ChannelTipo;
  const meta = CHANNEL_TYPE_META[safeTipo];

  const renderIcon = () => {
    switch (safeTipo) {
      case "whatsapp_cloud":
        return <MessageCircle size={size} />;
      case "whatsapp_qr":
        return <QrCode size={size} />;
      case "instagram":
        return <Camera size={size} />;
      case "messenger":
        return <MessagesSquare size={size} />;
      case "telegram":
        return <Send size={size} />;
      case "email":
        return <Mail size={size} />;
      case "webchat":
      default:
        return <Globe size={size} />;
    }
  };

  if (!withBadge) {
    return (
      <Tooltip title={meta.label}>
        <Box component="span" sx={{ color: meta.color, display: "inline-flex", alignItems: "center" }}>
          {renderIcon()}
        </Box>
      </Tooltip>
    );
  }

  return (
    <Tooltip title={meta.label}>
      <Box
        sx={{
          width: size + 14,
          height: size + 14,
          borderRadius: 2,
          bgcolor: `${meta.color}1f`,
          color: meta.color,
          border: `1px solid ${meta.color}44`,
          display: "inline-flex",
          alignItems: "center",
          justifyContent: "center",
          flexShrink: 0,
        }}
      >
        {renderIcon()}
      </Box>
    </Tooltip>
  );
}
