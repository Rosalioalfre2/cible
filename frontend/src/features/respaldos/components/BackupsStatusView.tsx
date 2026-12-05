"use client";

import { useQuery } from "@tanstack/react-query";
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  Grid,
  Paper,
  Skeleton,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Typography,
} from "@mui/material";
import { Database, HardDrive, RefreshCw } from "lucide-react";
import { parseApiError } from "@/utils/apiError";
import { formatDateTime } from "@/utils/format";
import { notifyError } from "@/utils/notify";
import { getBackupsStatus } from "../api";

function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let val = bytes;
  let idx = 0;
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024;
    idx += 1;
  }
  return `${val.toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
}

export function BackupsStatusView() {
  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: ["core", "respaldos"],
    queryFn: async () => {
      try {
        return await getBackupsStatus();
      } catch (err) {
        notifyError(err, "No se pudo consultar el estado de los respaldos.");
        throw err;
      }
    },
  });

  if (isLoading) {
    return (
      <Box sx={{ maxWidth: 1200, mx: "auto", display: "flex", flexDirection: "column", gap: 2.5 }}>
        <Skeleton variant="rounded" height={64} />
        <Grid container spacing={2}>
          {Array.from({ length: 4 }).map((_, i) => (
            <Grid size={{ xs: 6, md: 3 }} key={i}>
              <Skeleton variant="rounded" height={92} />
            </Grid>
          ))}
        </Grid>
        <Skeleton variant="rounded" height={280} />
      </Box>
    );
  }

  if (isError || !data) {
    return (
      <Box sx={{ maxWidth: 960, mx: "auto" }}>
        <Alert severity="error">{parseApiError(error, "Error al cargar los respaldos.").message}</Alert>
      </Box>
    );
  }

  return (
    <Box sx={{ maxWidth: 1200, mx: "auto", display: "flex", flexDirection: "column", gap: 2.5 }}>
      <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 2 }}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
          <HardDrive size={24} />
          <Box>
            <Typography variant="h5" sx={{ fontWeight: 800 }}>
              Estado de Respaldos (PostgreSQL + Media)
            </Typography>
            <Typography variant="body2" color="text.secondary">
              Lectura de copias diarias generadas en el volumen configurado ({data.directorio_configurado}).
            </Typography>
          </Box>
        </Box>

        <Button
          variant="outlined"
          size="small"
          startIcon={<RefreshCw size={15} />}
          onClick={() => refetch()}
          disabled={isFetching}
        >
          {isFetching ? "Actualizando..." : "Actualizar"}
        </Button>
      </Box>

      {!data.directorio_existe && (
        <Alert severity="warning">
          El directorio configurado (<code>{data.directorio_configurado}</code>) aún no existe o no
          ha sido montado en este entorno. Consulta <code>infra/backup/README.md</code> para
          ejecutar el primer respaldo.
        </Alert>
      )}

      <Grid container spacing={2}>
        <Grid size={{ xs: 6, md: 3 }}>
          <Card variant="outlined">
            <CardContent sx={{ py: 1.5 }}>
              <Typography variant="h5" sx={{ fontWeight: 800 }}>
                {data.total_respaldos}
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Respaldos disponibles
              </Typography>
            </CardContent>
          </Card>
        </Grid>
        <Grid size={{ xs: 6, md: 3 }}>
          <Card variant="outlined">
            <CardContent sx={{ py: 1.5 }}>
              <Typography variant="h6" sx={{ fontWeight: 800 }}>
                {data.ultimo_respaldo ? formatDateTime(data.ultimo_respaldo) : "Sin registros"}
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Último respaldo
              </Typography>
            </CardContent>
          </Card>
        </Grid>
        <Grid size={{ xs: 6, md: 3 }}>
          <Card variant="outlined">
            <CardContent sx={{ py: 1.5 }}>
              <Typography variant="h5" sx={{ fontWeight: 800 }}>
                {formatBytes(data.tamano_total_bytes)}
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Espacio total ocupado
              </Typography>
            </CardContent>
          </Card>
        </Grid>
        <Grid size={{ xs: 6, md: 3 }}>
          <Card variant="outlined">
            <CardContent sx={{ py: 1.5 }}>
              <Typography variant="h5" sx={{ fontWeight: 800 }}>
                {data.retencion_dias} días
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Retención configurada
              </Typography>
            </CardContent>
          </Card>
        </Grid>
      </Grid>

      <TableContainer component={Paper} variant="outlined">
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Fecha y hora</TableCell>
              <TableCell>Base de datos</TableCell>
              <TableCell>Archivo PostgreSQL</TableCell>
              <TableCell>Archivos Media</TableCell>
              <TableCell>SHA-256 (DB)</TableCell>
              <TableCell>Estado</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {data.respaldos.length === 0 ? (
              <TableRow>
                <TableCell colSpan={6} align="center" sx={{ py: 4 }}>
                  <Database size={28} style={{ opacity: 0.4, marginBottom: 6 }} />
                  <Typography color="text.secondary">
                    No se encontraron archivos de respaldo en el directorio configurado.
                  </Typography>
                </TableCell>
              </TableRow>
            ) : (
              data.respaldos.map((b) => (
                <TableRow key={b.id} hover>
                  <TableCell>{formatDateTime(b.timestamp)}</TableCell>
                  <TableCell>
                    <Typography variant="body2" sx={{ fontWeight: 600 }}>
                      {b.database || "PostgreSQL"}
                    </Typography>
                    {b.pg_version && (
                      <Typography variant="caption" color="text.secondary">
                        v{b.pg_version}
                      </Typography>
                    )}
                  </TableCell>
                  <TableCell>
                    <code>{b.db_file || "—"}</code>
                    <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>
                      {formatBytes(b.db_size_bytes)}
                    </Typography>
                  </TableCell>
                  <TableCell>
                    {b.media_file ? (
                      <>
                        <code>{b.media_file}</code>
                        <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>
                          {formatBytes(b.media_size_bytes)}
                        </Typography>
                      </>
                    ) : (
                      <Typography variant="caption" color="text.secondary">
                        Sin archivo media
                      </Typography>
                    )}
                  </TableCell>
                  <TableCell>
                    <code>{b.db_sha256 ? `${b.db_sha256.slice(0, 12)}…` : "—"}</code>
                  </TableCell>
                  <TableCell>
                    <Chip
                      size="small"
                      color={b.status === "ok" ? "success" : "warning"}
                      label={b.status === "ok" ? "Verificado" : b.status}
                    />
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </TableContainer>

      <Alert severity="info">
        Esta vista es de solo lectura. La creación de copias, rotación y pruebas mensuales en
        contenedor limpio se ejecutan mediante <code>infra/backup/backup.sh</code> y{" "}
        <code>infra/backup/verify_restore_clean_container.sh</code> (ver{" "}
        <code>infra/backup/README.md</code>).
      </Alert>
    </Box>
  );
}
