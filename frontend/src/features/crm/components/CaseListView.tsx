"use client";

import Link from "next/link";
import {
  Alert,
  Box,
  Card,
  Chip,
  FormControl,
  IconButton,
  InputLabel,
  MenuItem,
  Pagination,
  Select,
  Skeleton,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Tooltip,
  Typography,
} from "@mui/material";
import { Eye, FolderKanban } from "lucide-react";
import { formatDateTime } from "@/utils/format";
import { PRIORIDAD_META } from "../constants";
import type { Case, CaseFilters, PaginatedCaseList } from "../types";
import { SemaphoreChip } from "./SemaphoreChip";

interface CaseListViewProps {
  data?: PaginatedCaseList;
  isLoading: boolean;
  isError: boolean;
  error?: unknown;
  filters: CaseFilters;
  onFiltersChange: (updater: (prev: CaseFilters) => CaseFilters) => void;
  onSelectCase: (caseId: number) => void;
}

export function CaseListView({
  data,
  isLoading,
  isError,
  error,
  filters,
  onFiltersChange,
  onSelectCase,
}: CaseListViewProps) {
  const cases: Case[] = data?.results ?? [];
  const totalPages = data?.total_pages ?? 1;

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
      <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 1 }}>
        <Typography variant="body2" color="text.secondary">
          Total de casos: <strong>{data?.count ?? 0}</strong>
        </Typography>
        <FormControl size="small" sx={{ minWidth: 210 }}>
          <InputLabel>Ordenar por</InputLabel>
          <Select
            label="Ordenar por"
            value={filters.ordering ?? "-actualizado_en"}
            onChange={(e) =>
              onFiltersChange((prev) => ({ ...prev, ordering: e.target.value, page: 1 }))
            }
          >
            <MenuItem value="-actualizado_en">Actualizados recientemente</MenuItem>
            <MenuItem value="-creado_en">Más recientes primero</MenuItem>
            <MenuItem value="creado_en">Más antiguos primero</MenuItem>
            <MenuItem value="fecha_limite">Fecha límite próxima</MenuItem>
            <MenuItem value="-fecha_limite">Fecha límite lejana</MenuItem>
            <MenuItem value="prioridad">Prioridad</MenuItem>
          </Select>
        </FormControl>
      </Box>

      {isError && (
        <Alert severity="error">
          No se pudo cargar la lista de casos:{" "}
          {error instanceof Error ? error.message : "Error inesperado"}
        </Alert>
      )}

      <Card variant="outlined">
        <TableContainer>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Caso</TableCell>
                <TableCell>Etapa</TableCell>
                <TableCell>Contacto</TableCell>
                <TableCell>Prioridad</TableCell>
                <TableCell>Semáforo / Próx. Actividad</TableCell>
                <TableCell>Área / Responsable</TableCell>
                <TableCell>Fecha límite</TableCell>
                <TableCell align="right">Ver</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {isLoading ? (
                Array.from({ length: 6 }).map((_, i) => (
                  <TableRow key={i}>
                    <TableCell colSpan={8}>
                      <Skeleton height={38} />
                    </TableCell>
                  </TableRow>
                ))
              ) : cases.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={8} align="center" sx={{ py: 6 }}>
                    <FolderKanban size={28} style={{ opacity: 0.4, marginBottom: 6 }} />
                    <Typography variant="body2" color="text.secondary">
                      No hay casos que coincidan con los filtros actuales.
                    </Typography>
                  </TableCell>
                </TableRow>
              ) : (
                cases.map((c) => {
                  const prio = PRIORIDAD_META[c.prioridad ?? "media"];
                  return (
                    <TableRow
                      key={c.id}
                      hover
                      sx={{ cursor: "pointer" }}
                      onClick={() => onSelectCase(c.id)}
                    >
                      <TableCell>
                        <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700 }}>
                          {c.codigo}
                        </Typography>
                        <Typography variant="body2" sx={{ fontWeight: 700 }}>
                          {c.titulo}
                        </Typography>
                      </TableCell>
                      <TableCell>
                        <Chip
                          size="small"
                          label={c.etapa_nombre}
                          variant="outlined"
                          sx={{
                            bgcolor: c.etapa_color ? `${c.etapa_color}22` : undefined,
                            borderColor: c.etapa_color || undefined,
                          }}
                        />
                      </TableCell>
                      <TableCell onClick={(e) => e.stopPropagation()}>
                        <Link
                          href={`/contactos/${c.contacto}`}
                          style={{ fontWeight: 650, textDecoration: "none", color: "inherit" }}
                        >
                          {c.contacto_nombre}
                        </Link>
                        {c.organizacion_aliada_nombre && (
                          <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>
                            {c.organizacion_aliada_nombre}
                          </Typography>
                        )}
                      </TableCell>
                      <TableCell>
                        <Chip size="small" color={prio.color} label={prio.label} />
                      </TableCell>
                      <TableCell>
                        <SemaphoreChip
                          semaforo={c.semaforo_actividad}
                          proximaActividad={c.proxima_actividad}
                        />
                      </TableCell>
                      <TableCell>
                        <Typography variant="body2">{c.departamento_nombre || "—"}</Typography>
                        <Typography variant="caption" color="text.secondary">
                          {c.asignado_a_nombre || "Sin asignar"}
                        </Typography>
                      </TableCell>
                      <TableCell>{formatDateTime(c.fecha_limite)}</TableCell>
                      <TableCell align="right">
                        <Tooltip title="Abrir detalle y Chatter">
                          <IconButton
                            size="small"
                            onClick={(e) => {
                              e.stopPropagation();
                              onSelectCase(c.id);
                            }}
                          >
                            <Eye size={15} />
                          </IconButton>
                        </Tooltip>
                      </TableCell>
                    </TableRow>
                  );
                })
              )}
            </TableBody>
          </Table>
        </TableContainer>
      </Card>

      {totalPages > 1 && (
        <Box sx={{ display: "flex", justifyContent: "flex-end" }}>
          <Pagination
            count={totalPages}
            page={filters.page ?? 1}
            onChange={(_, p) => onFiltersChange((prev) => ({ ...prev, page: p }))}
            color="primary"
          />
        </Box>
      )}
    </Box>
  );
}
