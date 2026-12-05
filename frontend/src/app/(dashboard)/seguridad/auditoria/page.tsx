"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Box,
  Chip,
  Paper,
  Skeleton,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  Typography,
} from "@mui/material";
import { ScrollText } from "lucide-react";
import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { apiClient } from "@/lib/api";
import { formatDateTime } from "@/utils/format";
import { PERMISOS } from "@/utils/permisos";

export default function AuditoriaPage() {
  const [search, setSearch] = useState("");

  const { data: logsPage, isLoading } = useQuery({
    queryKey: ["core", "auditoria"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/core/auditoria/");
      if (error || !data) throw error;
      return data;
    },
  });

  const rows = (logsPage?.results || []).filter((r) => {
    if (!search.trim()) return true;
    const q = search.toLowerCase();
    return (
      r.evento.toLowerCase().includes(q) ||
      (r.email_referencia || "").toLowerCase().includes(q) ||
      (r.ip || "").toLowerCase().includes(q)
    );
  });

  return (
    <PermissionGuard permission={PERMISOS.core.auditoria.ver}>
      <Box sx={{ maxWidth: 1200, mx: "auto", display: "flex", flexDirection: "column", gap: 2.5 }}>
        <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 2 }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
            <ScrollText size={24} />
            <Box>
              <Typography variant="h5" sx={{ fontWeight: 800 }}>
                Bitácora de Auditoría y Seguridad
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Registro inmutable de inicios de sesión, bloqueos, cambios de roles, 2FA y ediciones de marca.
              </Typography>
            </Box>
          </Box>
          <TextField
            size="small"
            placeholder="Filtrar por evento, correo o IP..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </Box>

        <TableContainer component={Paper} variant="outlined">
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Fecha y hora</TableCell>
                <TableCell>Evento</TableCell>
                <TableCell>Usuario / Correo</TableCell>
                <TableCell>IP</TableCell>
                <TableCell>Resultado</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {isLoading ? (
                Array.from({ length: 5 }).map((_, i) => (
                  <TableRow key={i}>
                    <TableCell colSpan={5}>
                      <Skeleton height={32} />
                    </TableCell>
                  </TableRow>
                ))
              ) : rows.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={5} align="center" sx={{ py: 4 }}>
                    <Typography color="text.secondary">Sin registros de auditoría.</Typography>
                  </TableCell>
                </TableRow>
              ) : (
                rows.map((r) => (
                  <TableRow key={r.id} hover>
                    <TableCell>{formatDateTime(r.creado_en)}</TableCell>
                    <TableCell>
                      <Chip size="small" label={r.evento} variant="outlined" />
                    </TableCell>
                    <TableCell>
                      <Typography variant="body2" sx={{ fontWeight: 600 }}>
                        {r.usuario_nombre || "—"}
                      </Typography>
                      <Typography variant="caption" color="text.secondary">
                        {r.email_referencia || "—"}
                      </Typography>
                    </TableCell>
                    <TableCell>
                      <code>{r.ip || "—"}</code>
                    </TableCell>
                    <TableCell>
                      <Chip
                        size="small"
                        color={r.exito ? "success" : "error"}
                        label={r.exito ? "Éxito" : "Denegado"}
                      />
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </TableContainer>
      </Box>
    </PermissionGuard>
  );
}
