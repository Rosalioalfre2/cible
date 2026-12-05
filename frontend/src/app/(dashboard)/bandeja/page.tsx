"use client";

import { Alert, Box, Typography } from "@mui/material";

export default function BandejaPlaceholderPage() {
  return (
    <Box sx={{ maxWidth: 800, mx: "auto" }}>
      <Typography variant="h5" sx={{ fontWeight: 800,  mb: 1.5 }}>
        Bandeja Omnicanal
      </Typography>
      <Alert severity="info">
        Este módulo se activará en la <strong>Fase 2</strong> junto con los conectores de WhatsApp Oficial, WhatsApp Business QR, Instagram, Facebook Messenger y Chat Web.
      </Alert>
    </Box>
  );
}
