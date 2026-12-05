"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Box,
  Button,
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
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import { Building2, Edit2, Plus, Search, Trash2 } from "lucide-react";
import { useAuthStore } from "@/store/useAuthStore";
import { notifyError, notifySuccess } from "@/utils/notify";
import { PERMISOS } from "@/utils/permisos";
import { deleteAlliedOrg, listAlliedOrgs, listCustomFieldDefinitions } from "../api";
import type { AlliedOrganization } from "../types";
import { AlliedOrgFormDialog } from "./AlliedOrgFormDialog";

export function AlliedOrganizationsTab() {
  const queryClient = useQueryClient();
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const canCreate = hasPermission(PERMISOS.contactos.contacto.crear);
  const canEdit = hasPermission(PERMISOS.contactos.contacto.editar);
  const canDelete = hasPermission(PERMISOS.contactos.contacto.eliminar);

  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [activoFilter, setActivoFilter] = useState<"" | "true" | "false">("");
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingOrg, setEditingOrg] = useState<AlliedOrganization | null>(null);

  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["contacts", "allied-orgs", { page, search, activoFilter }],
    queryFn: () => listAlliedOrgs({ page, page_size: 25, search, activo: activoFilter }),
  });

  const { data: orgFieldsData } = useQuery({
    queryKey: ["contacts", "custom-fields", "organizacion_aliada"],
    queryFn: () => listCustomFieldDefinitions("organizacion_aliada", true),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => deleteAlliedOrg(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["contacts", "allied-orgs"] });
      notifySuccess("Organización aliada eliminada.");
    },
    onError: (err) => notifyError(err, "No se pudo eliminar la organización."),
  });

  const orgs = data?.results ?? [];
  const totalPages = data?.total_pages ?? 1;

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
      <Box sx={{ display: "flex", gap: 1.5, flexWrap: "wrap", alignItems: "center" }}>
        <TextField
          size="small"
          placeholder="Buscar organización, siglas, sector o ciudad..."
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          sx={{ minWidth: 280, flex: 1 }}
          slotProps={{
            input: {
              startAdornment: <Search size={16} style={{ marginRight: 8, opacity: 0.6 }} />,
            },
          }}
        />
        <FormControl size="small" sx={{ minWidth: 150 }}>
          <InputLabel>Estado</InputLabel>
          <Select
            label="Estado"
            value={activoFilter}
            onChange={(e) => {
              setActivoFilter(e.target.value as "" | "true" | "false");
              setPage(1);
            }}
          >
            <MenuItem value="">Todas</MenuItem>
            <MenuItem value="true">Activas</MenuItem>
            <MenuItem value="false">Inactivas</MenuItem>
          </Select>
        </FormControl>
        {canCreate && (
          <Button
            variant="contained"
            startIcon={<Plus size={16} />}
            onClick={() => {
              setEditingOrg(null);
              setDialogOpen(true);
            }}
          >
            Nueva organización
          </Button>
        )}
      </Box>

      {isError && (
        <Alert severity="error">
          Error cargando organizaciones aliadas:{" "}
          {error instanceof Error ? error.message : "Error desconocido"}
        </Alert>
      )}

      <Card variant="outlined">
        <TableContainer>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Organización</TableCell>
                <TableCell>Tipo / Sector</TableCell>
                <TableCell>Contacto</TableCell>
                <TableCell>Ubicación</TableCell>
                <TableCell align="center">Contactos</TableCell>
                <TableCell>Estado</TableCell>
                <TableCell align="right">Acciones</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {isLoading ? (
                Array.from({ length: 5 }).map((_, i) => (
                  <TableRow key={i}>
                    <TableCell colSpan={7}>
                      <Skeleton height={34} />
                    </TableCell>
                  </TableRow>
                ))
              ) : orgs.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={7} align="center" sx={{ py: 5 }}>
                    <Building2 size={28} style={{ opacity: 0.4, marginBottom: 6 }} />
                    <Typography variant="body2" color="text.secondary">
                      No hay organizaciones aliadas registradas con los filtros actuales.
                    </Typography>
                  </TableCell>
                </TableRow>
              ) : (
                orgs.map((org) => (
                  <TableRow key={org.id} hover>
                    <TableCell>
                      <Typography variant="body2" sx={{ fontWeight: 700 }}>
                        {org.nombre}
                      </Typography>
                      {org.siglas && (
                        <Typography variant="caption" color="text.secondary">
                          {org.siglas}
                        </Typography>
                      )}
                    </TableCell>
                    <TableCell>
                      <Typography variant="body2">{org.tipo || "aliada"}</Typography>
                      {org.sector && (
                        <Typography variant="caption" color="text.secondary">
                          {org.sector}
                        </Typography>
                      )}
                    </TableCell>
                    <TableCell>
                      <Typography variant="body2">{org.correo || "—"}</Typography>
                      <Typography variant="caption" color="text.secondary">
                        {org.telefono || ""}
                      </Typography>
                    </TableCell>
                    <TableCell>
                      {[org.ciudad, org.pais].filter(Boolean).join(", ") || "—"}
                    </TableCell>
                    <TableCell align="center">
                      <Chip label={org.contactos_count ?? 0} size="small" variant="outlined" />
                    </TableCell>
                    <TableCell>
                      <Chip
                        size="small"
                        color={org.activo !== false ? "success" : "default"}
                        label={org.activo !== false ? "Activa" : "Inactiva"}
                      />
                    </TableCell>
                    <TableCell align="right">
                      {canEdit && (
                        <Tooltip title="Editar">
                          <IconButton
                            size="small"
                            onClick={() => {
                              setEditingOrg(org);
                              setDialogOpen(true);
                            }}
                          >
                            <Edit2 size={15} />
                          </IconButton>
                        </Tooltip>
                      )}
                      {canDelete && (
                        <Tooltip title="Eliminar">
                          <IconButton
                            size="small"
                            color="error"
                            disabled={deleteMutation.isPending}
                            onClick={() => {
                              if (
                                window.confirm(
                                  `¿Eliminar la organización "${org.nombre}"?`,
                                )
                              ) {
                                deleteMutation.mutate(org.id);
                              }
                            }}
                          >
                            <Trash2 size={15} />
                          </IconButton>
                        </Tooltip>
                      )}
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </TableContainer>
      </Card>

      {totalPages > 1 && (
        <Box sx={{ display: "flex", justifyContent: "flex-end" }}>
          <Pagination
            count={totalPages}
            page={page}
            onChange={(_, p) => setPage(p)}
            color="primary"
          />
        </Box>
      )}

      <AlliedOrgFormDialog
        open={dialogOpen}
        onClose={() => setDialogOpen(false)}
        org={editingOrg}
        customFields={orgFieldsData?.results ?? []}
      />
    </Box>
  );
}
