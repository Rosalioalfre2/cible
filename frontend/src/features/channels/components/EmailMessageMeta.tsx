"use client";

import { Box, Button, Chip, Typography } from "@mui/material";
import { FileText, Mail, ShieldAlert } from "lucide-react";

interface EmailAttachmentItem {
  filename?: string;
  url?: string;
  mime?: string;
  size?: number;
}

interface EmailMessageMetaProps {
  meta: Record<string, unknown>;
  isOutbound: boolean;
}

export function EmailMessageMeta({ meta, isOutbound }: EmailMessageMetaProps) {
  const subject = typeof meta.subject === "string" ? meta.subject.trim() : "";
  const cc = Array.isArray(meta.cc) ? meta.cc.map(String).filter(Boolean) : [];
  const bcc = Array.isArray(meta.bcc) ? meta.bcc.map(String).filter(Boolean) : [];
  const blockedImages = typeof meta.imagenes_remotas_bloqueadas === "number" ? meta.imagenes_remotas_bloqueadas : 0;
  const attachments = Array.isArray(meta.attachments)
    ? (meta.attachments as EmailAttachmentItem[]).filter((a) => a && a.filename)
    : [];

  if (!subject && cc.length === 0 && bcc.length === 0 && attachments.length === 0 && blockedImages === 0) {
    return null;
  }

  return (
    <Box
      sx={{
        mb: 0.75,
        pb: 0.65,
        borderBottom: "1px solid",
        borderColor: isOutbound ? "rgba(255,255,255,0.22)" : "divider",
        display: "flex",
        flexDirection: "column",
        gap: 0.35,
      }}
    >
      {subject && (
        <Box sx={{ display: "flex", alignItems: "center", gap: 0.6 }}>
          <Mail size={13} />
          <Typography variant="caption" sx={{ fontWeight: 700, fontSize: 11.5 }}>
            Asunto: {subject}
          </Typography>
        </Box>
      )}
      {cc.length > 0 && (
        <Typography variant="caption" sx={{ fontSize: 10.5, opacity: 0.85 }}>
          CC: {cc.join(", ")}
        </Typography>
      )}
      {bcc.length > 0 && (
        <Typography variant="caption" sx={{ fontSize: 10.5, opacity: 0.85 }}>
          BCC: {bcc.join(", ")}
        </Typography>
      )}
      {blockedImages > 0 && (
        <Box sx={{ display: "flex", alignItems: "center", gap: 0.5, mt: 0.2 }}>
          <Chip
            size="small"
            icon={<ShieldAlert size={11} />}
            label={`${blockedImages} imagen(es) remota(s) bloqueada(s) por seguridad`}
            sx={{ height: 18, fontSize: 10 }}
          />
        </Box>
      )}
      {attachments.length > 0 && (
        <Box sx={{ display: "flex", gap: 0.5, flexWrap: "wrap", mt: 0.35 }}>
          {attachments.map((att, idx) =>
            att.url ? (
              <Button
                key={`${att.filename}-${idx}`}
                component="a"
                href={att.url}
                target="_blank"
                rel="noopener noreferrer"
                size="small"
                variant="outlined"
                startIcon={<FileText size={12} />}
                sx={{
                  py: 0.15,
                  px: 0.8,
                  fontSize: 11,
                  color: "inherit",
                  borderColor: isOutbound ? "rgba(255,255,255,0.45)" : "divider",
                }}
              >
                {att.filename}
              </Button>
            ) : (
              <Chip
                key={`${att.filename}-${idx}`}
                size="small"
                icon={<FileText size={11} />}
                label={att.filename}
                sx={{ height: 20, fontSize: 10.5 }}
              />
            ),
          )}
        </Box>
      )}
    </Box>
  );
}
