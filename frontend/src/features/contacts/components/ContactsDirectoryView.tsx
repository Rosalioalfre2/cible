"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Box,
  Button,
  Card,
  Checkbox,
  Chip,
  FormControl,
  FormControlLabel,
  IconButton,
  InputLabel,
  Menu,
  MenuItem,
  Pagination,
  Select,
  Skeleton,
  Tab,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Tabs,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import {
  Archive,
  ArchiveRestore,
  Download,
  Edit2,
  Eye,
  FileLock2,
  GitMerge,
  Plus,
  Search,
  ShieldCheck,
  Upload,
  Users,
} from "lucide-react";
import { useAuthStore } from "@/store/useAuthStore";
import { formatDateTime } from "@/utils/format";
import { notifyError, notifySuccess } from "@/utils/notify";
import { PERMISOS } from "@/utils/permisos";
import {
  archiveContact,
  exportContactsFile,
  listActiveUsers,
  listAlliedOrgs,
  listContactTags,
  listContacts,
  listCustomFieldDefinitions,
  restoreContact,
} from "../api";
import { HABEAS_DATA_META } from "../constants";
import type { Contact, ContactFilters } from "../types";
import { AlliedOrganizationsTab } from "./AlliedOrganizationsTab";
import { ContactFormDialog } from "./ContactFormDialog";
import { HabeasDataDialog } from "./HabeasDataDialog";
import { ImportContactsDialog } from "./ImportContactsDialog";
import { TagsAndFieldsTab } from "./TagsAndFieldsTab";

export function ContactsDirectoryView() {
  const queryClient = useQueryClient();
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const canCreate = hasPermission(PERMISOS.contactos.contacto.crear);
  const canEdit = hasPermission(PERMISOS.contactos.contacto.editar);
  const canDelete = hasPermission(PERMISOS.contactos.contacto.eliminar);
  const canExport = hasPermission(PERMISOS.contactos.contacto.exportar);
  const canViewHabeasReq = hasPermission(PERMISOS.contactos.habeasData.ver);
  const canMerge = hasPermission(PERMISOS.contactos.contacto.fusionar);

  const [sectionTab, setSectionTab] = useState(0);
  const [filters, setFilters] = useState<ContactFilters>({
    page: 1,
    page_size: 25,
    search: "",
    etiqueta: "",
    habeas_data_estado: "",
    organizacion_aliada: "",
    propietario: "",
    incluir_archivados: false,
  });

  const [formOpen, setFormOpen] = useState(false);
  const [editingContact, setEditingContact] = useState<Contact | null>(null);
  const [importOpen, setImportOpen] = useState(false);
  const [habeasTarget, setHabeasTarget] = useState<Contact | null>(null);
  const [exportAnchor, setExportAnchor] = useState<null | HTMLElement>(null);
  const [exporting, setExporting] = useState(false);

  const contactsQuery = useQuery({
    queryKey: ["contacts", "list", filters],
    queryFn: () => listContacts(filters),
    enabled: sectionTab === 0,
  });

  const tagsQuery = useQuery({
    queryKey: ["contacts", "tags"],
    queryFn: () => listContactTags(),
  });

  const orgsQuery = useQuery({
    queryKey: ["contacts", "allied-orgs", "options"],
    queryFn: () => listAlliedOrgs({ page_size: 100 }),
  });

  const usersQuery = useQuery({
    queryKey: ["core", "active-users"],
    queryFn: () => listActiveUsers(),
  });

  const customFieldsQuery = useQuery({
    queryKey: ["contacts", "custom-fields", "contacto"],
    queryFn: () => listCustomFieldDefinitions("contacto", true),
  });

  const archiveMutation = useMutation({
    mutationFn: (id: number) => archiveContact(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["contacts"] });
      notifySuccess("Contacto archivado.");
    },
    onError: (err) => notifyError(err, "No se pudo archivar el contacto."),
  });

  const restoreMutation = useMutation({
    mutationFn: (id: number) => restoreContact(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["contacts"] });
      notifySuccess("Contacto restaurado.");
    },
    onError: (err) => notifyError(err, "No se pudo restaurar el contacto."),
  });

  const handleExport = async (formato: "xlsx" | "csv") => {
    setExportAnchor(null);
    setExporting(true);
    try {
      await exportContactsFile(formato, filters);
      notifySuccess(`Exportación ${formato.toUpperCase()} generada.`);
    } catch (err) {
      notifyError(err, "No se pudo exportar el directorio.");
    } finally {
      setExporting(false);
    }
  };

  const contacts = contactsQuery.data?.results ?? [];
  const totalPages = contactsQuery.data?.total_pages ?? 1;
  const totalCount = contactsQuery.data?.count ?? 0;

  return (
    <Box sx={{ maxWidth: 1360, mx: "auto", display: "flex", flexDirection: "column", gap: 2.5 }}>
      <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 2 }}>
        <Box>
          <Typography variant="h5" sx={{ fontWeight: 800 }}>
            Contactos 360° y Organizaciones Aliadas
          </Typography>
          <Typography variant="body2" color="text.secondary">
            Directorio omnicanal, consentimiento Habeas Data, etiquetas, campos dinámicos e
            importación/exportación.
          </Typography>
        </Box>

        {sectionTab === 0 && (
          <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
            {canMerge && (
              <Button component={Link} href="/contactos/duplicados" variant="outlined" size="small" startIcon={<GitMerge size={15} />}>
                Duplicados
              </Button>
            )}
            {canViewHabeasReq && (
              <Button
                component={Link}
                href="/contactos/solicitudes"
                variant="outlined"
                size="small"
                startIcon={<FileLock2 size={15} />}
              >
                Solicitudes ARCO
              </Button>
            )}
            {canExport && (
              <>
                <Button
                  variant="outlined"
                  size="small"
                  startIcon={<Upload size={15} />}
                  onClick={() => setImportOpen(true)}
                >
                  Importar
                </Button>
                <Button
                  variant="outlined"
                  size="small"
                  startIcon={<Download size={15} />}
                  onClick={(e) => setExportAnchor(e.currentTarget)}
                  disabled={exporting}
                >
                  {exporting ? "Exportando..." : "Exportar"}
                </Button>
                <Menu
                  anchorEl={exportAnchor}
                  open={Boolean(exportAnchor)}
                  onClose={() => setExportAnchor(null)}
                >
                  <MenuItem onClick={() => handleExport("xlsx")}>Excel (.xlsx)</MenuItem>
                  <MenuItem onClick={() => handleExport("csv")}>CSV (.csv)</MenuItem>
                </Menu>
              </>
            )}
            {canCreate && (
              <Button
                variant="contained"
                size="small"
                startIcon={<Plus size={16} />}
                onClick={() => {
                  setEditingContact(null);
                  setFormOpen(true);
                }}
              >
                Nuevo contacto
              </Button>
            )}
          </Box>
        )}
      </Box>

      <Box sx={{ borderBottom: 1, borderColor: "divider" }}>
        <Tabs value={sectionTab} onChange={(_, v) => setSectionTab(v)}>
          <Tab label={`Contactos (${totalCount})`} />
          <Tab label="Organizaciones Aliadas" />
          <Tab label="Etiquetas y Campos Dinámicos" />
        </Tabs>
      </Box>

      {sectionTab === 0 && (
        <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <Card variant="outlined" sx={{ p: 2 }}>
            <Box sx={{ display: "flex", gap: 1.5, flexWrap: "wrap", alignItems: "center" }}>
              <TextField
                size="small"
                placeholder="Buscar nombre, correo, teléfono, WhatsApp, IG u organización..."
                value={filters.search ?? ""}
                onChange={(e) => setFilters((f) => ({ ...f, search: e.target.value, page: 1 }))}
                sx={{ minWidth: 280, flex: 1 }}
                slotProps={{
                  input: {
                    startAdornment: <Search size={16} style={{ marginRight: 8, opacity: 0.6 }} />,
                  },
                }}
              />

              <FormControl size="small" sx={{ minWidth: 165 }}>
                <InputLabel>Habeas Data</InputLabel>
                <Select
                  label="Habeas Data"
                  value={filters.habeas_data_estado ?? ""}
                  onChange={(e) =>
                    setFilters((f) => ({ ...f, habeas_data_estado: e.target.value, page: 1 }))
                  }
                >
                  <MenuItem value="">Todos</MenuItem>
                  {Object.entries(HABEAS_DATA_META).map(([k, meta]) => (
                    <MenuItem key={k} value={k}>
                      {meta.label}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>

              <FormControl size="small" sx={{ minWidth: 165 }}>
                <InputLabel>Etiqueta</InputLabel>
                <Select
                  label="Etiqueta"
                  value={filters.etiqueta ?? ""}
                  onChange={(e) => setFilters((f) => ({ ...f, etiqueta: e.target.value, page: 1 }))}
                >
                  <MenuItem value="">Todas</MenuItem>
                  {(tagsQuery.data?.results ?? []).map((t) => (
                    <MenuItem key={t.id} value={String(t.id)}>
                      {t.nombre}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>

              <FormControl size="small" sx={{ minWidth: 190 }}>
                <InputLabel>Organización aliada</InputLabel>
                <Select
                  label="Organización aliada"
                  value={filters.organizacion_aliada ?? ""}
                  onChange={(e) =>
                    setFilters((f) => ({ ...f, organizacion_aliada: e.target.value, page: 1 }))
                  }
                >
                  <MenuItem value="">Todas</MenuItem>
                  {(orgsQuery.data?.results ?? []).map((o) => (
                    <MenuItem key={o.id} value={String(o.id)}>
                      {o.nombre}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>

              <FormControl size="small" sx={{ minWidth: 170 }}>
                <InputLabel>Responsable</InputLabel>
                <Select
                  label="Responsable"
                  value={filters.propietario ?? ""}
                  onChange={(e) =>
                    setFilters((f) => ({ ...f, propietario: e.target.value, page: 1 }))
                  }
                >
                  <MenuItem value="">Todos</MenuItem>
                  <MenuItem value="me">Mis contactos</MenuItem>
                  {(usersQuery.data ?? []).map((u) => (
                    <MenuItem key={u.id} value={String(u.id)}>
                      {u.nombre_completo || u.email}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>

              <FormControlLabel
                control={
                  <Checkbox
                    size="small"
                    checked={Boolean(filters.incluir_archivados)}
                    onChange={(e) =>
                      setFilters((f) => ({
                        ...f,
                        incluir_archivados: e.target.checked,
                        page: 1,
                      }))
                    }
                  />
                }
                label="Incluir archivados"
              />
            </Box>
          </Card>

          {contactsQuery.isError && (
            <Alert severity="error">
              Error cargando contactos:{" "}
              {contactsQuery.error instanceof Error
                ? contactsQuery.error.message
                : "Error inesperado"}
            </Alert>
          )}

          <Card variant="outlined">
            <TableContainer>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>Contacto</TableCell>
                    <TableCell>Canales</TableCell>
                    <TableCell>Organización Aliada</TableCell>
                    <TableCell>Etiquetas</TableCell>
                    <TableCell>Habeas Data</TableCell>
                    <TableCell>Responsable</TableCell>
                    <TableCell>Actualizado</TableCell>
                    <TableCell align="right">Acciones</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {contactsQuery.isLoading ? (
                    Array.from({ length: 6 }).map((_, idx) => (
                      <TableRow key={idx}>
                        <TableCell colSpan={8}>
                          <Skeleton height={38} />
                        </TableCell>
                      </TableRow>
                    ))
                  ) : contacts.length === 0 ? (
                    <TableRow>
                      <TableCell colSpan={8} align="center" sx={{ py: 6 }}>
                        <Users size={30} style={{ opacity: 0.4, marginBottom: 6 }} />
                        <Typography variant="body2" color="text.secondary">
                          No se encontraron contactos con los filtros aplicados.
                        </Typography>
                      </TableCell>
                    </TableRow>
                  ) : (
                    contacts.map((c) => {
                      const hd = HABEAS_DATA_META[c.habeas_data_estado ?? "pendiente"];
                      return (
                        <TableRow
                          key={c.id}
                          hover
                          sx={{ opacity: c.activo === false ? 0.6 : 1 }}
                        >
                          <TableCell>
                            <Link
                              href={`/contactos/${c.id}`}
                              style={{ textDecoration: "none", color: "inherit" }}
                            >
                              <Typography variant="body2" sx={{ fontWeight: 700 }}>
                                {c.nombre_completo}
                              </Typography>
                            </Link>
                            <Typography variant="caption" color="text.secondary">
                              {c.correo || "Sin correo"}
                            </Typography>
                          </TableCell>
                          <TableCell>
                            <Typography variant="body2">{c.telefono || "—"}</Typography>
                            <Typography variant="caption" color="text.secondary">
                              {[
                                c.whatsapp_id ? `WA:${c.whatsapp_id}` : null,
                                c.instagram_handle ? `IG:${c.instagram_handle}` : null,
                              ]
                                .filter(Boolean)
                                .join(" · ")}
                            </Typography>
                          </TableCell>
                          <TableCell>{c.organizacion_aliada_nombre || "—"}</TableCell>
                          <TableCell>
                            <Box sx={{ display: "flex", gap: 0.5, flexWrap: "wrap", maxWidth: 210 }}>
                              {c.etiquetas_detalle.length === 0 ? (
                                <Typography variant="caption" color="text.secondary">
                                  —
                                </Typography>
                              ) : (
                                c.etiquetas_detalle.map((t) => (
                                  <Chip
                                    key={t.id}
                                    size="small"
                                    label={t.nombre}
                                    variant="outlined"
                                    sx={{
                                      height: 22,
                                      fontSize: 11,
                                      bgcolor: t.color ? `${t.color}22` : undefined,
                                      borderColor: t.color || undefined,
                                    }}
                                  />
                                ))
                              )}
                            </Box>
                          </TableCell>
                          <TableCell>
                            <Chip size="small" color={hd.color} label={hd.label} />
                          </TableCell>
                          <TableCell>{c.propietario_nombre || "—"}</TableCell>
                          <TableCell>{formatDateTime(c.actualizado_en)}</TableCell>
                          <TableCell align="right" sx={{ whiteSpace: "nowrap" }}>
                            <Tooltip title="Ver Ficha 360°">
                              <IconButton size="small" component={Link} href={`/contactos/${c.id}`}>
                                <Eye size={15} />
                              </IconButton>
                            </Tooltip>
                            {canEdit && (
                              <>
                                <Tooltip title="Habeas Data">
                                  <IconButton size="small" onClick={() => setHabeasTarget(c)}>
                                    <ShieldCheck size={15} />
                                  </IconButton>
                                </Tooltip>
                                <Tooltip title="Editar">
                                  <IconButton
                                    size="small"
                                    onClick={() => {
                                      setEditingContact(c);
                                      setFormOpen(true);
                                    }}
                                  >
                                    <Edit2 size={15} />
                                  </IconButton>
                                </Tooltip>
                              </>
                            )}
                            {c.activo === false
                              ? canEdit && (
                                  <Tooltip title="Restaurar">
                                    <IconButton
                                      size="small"
                                      color="success"
                                      onClick={() => restoreMutation.mutate(c.id)}
                                    >
                                      <ArchiveRestore size={15} />
                                    </IconButton>
                                  </Tooltip>
                                )
                              : canDelete && (
                                  <Tooltip title="Archivar">
                                    <IconButton
                                      size="small"
                                      color="error"
                                      onClick={() => {
                                        if (
                                          window.confirm(
                                            `¿Archivar al contacto "${c.nombre_completo}"?`,
                                          )
                                        ) {
                                          archiveMutation.mutate(c.id);
                                        }
                                      }}
                                    >
                                      <Archive size={15} />
                                    </IconButton>
                                  </Tooltip>
                                )}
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
                onChange={(_, p) => setFilters((f) => ({ ...f, page: p }))}
                color="primary"
              />
            </Box>
          )}
        </Box>
      )}

      {sectionTab === 1 && <AlliedOrganizationsTab />}
      {sectionTab === 2 && <TagsAndFieldsTab />}

      <ContactFormDialog
        open={formOpen}
        onClose={() => setFormOpen(false)}
        contact={editingContact}
        tags={tagsQuery.data?.results ?? []}
        alliedOrgs={orgsQuery.data?.results ?? []}
        users={usersQuery.data ?? []}
        customFields={customFieldsQuery.data?.results ?? []}
      />

      <ImportContactsDialog open={importOpen} onClose={() => setImportOpen(false)} />

      {habeasTarget && (
        <HabeasDataDialog
          open={Boolean(habeasTarget)}
          onClose={() => setHabeasTarget(null)}
          contactId={habeasTarget.id}
          contactName={habeasTarget.nombre_completo}
          currentEstado={habeasTarget.habeas_data_estado}
        />
      )}
    </Box>
  );
}
