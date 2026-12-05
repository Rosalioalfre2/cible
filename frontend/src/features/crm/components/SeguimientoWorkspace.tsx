"use client";

import { useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Box,
  Button,
  Card,
  Chip,
  FormControl,
  InputLabel,
  MenuItem,
  Select,
  Skeleton,
  TextField,
  ToggleButton,
  ToggleButtonGroup,
  Typography,
} from "@mui/material";
import {
  AlertCircle,
  Calendar,
  CalendarCheck,
  CalendarClock,
  KanbanSquare,
  List,
  Plus,
  Search,
  Settings,
} from "lucide-react";
import {
  listActiveUsers,
  listAlliedOrgs,
  listContactTags,
} from "@/features/contacts/api";
import { useAuthStore } from "@/store/useAuthStore";
import { notifyError, notifySuccess } from "@/utils/notify";
import { PERMISOS } from "@/utils/permisos";
import {
  getBoardKanban,
  getSemaphoreSummary,
  listActivityTypes,
  listBoards,
  listCases,
  listDepartments,
  moveCaseStage,
} from "../api";
import { PRIORIDAD_META } from "../constants";
import type { Case, CaseFilters } from "../types";
import { ActivitiesView } from "./ActivitiesView";
import { BoardConfigDialog } from "./BoardConfigDialog";
import { CalendarView } from "./CalendarView";
import { CaseDetailDrawer } from "./CaseDetailDrawer";
import { CaseFormDialog } from "./CaseFormDialog";
import { CaseListView } from "./CaseListView";
import { KanbanView } from "./KanbanView";

type ViewMode = "kanban" | "lista" | "calendario" | "actividades";

export function SeguimientoWorkspace() {
  const queryClient = useQueryClient();
  const searchParams = useSearchParams();
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const canCreate = hasPermission(PERMISOS.seguimiento.caso.crear);
  const canEdit = hasPermission(PERMISOS.seguimiento.caso.editar);
  const canDelete = hasPermission(PERMISOS.seguimiento.caso.eliminar);

  const [viewMode, setViewMode] = useState<ViewMode>("kanban");
  const [selectedBoardId, setSelectedBoardId] = useState<number | "">("");
  const [filters, setFilters] = useState<CaseFilters>({
    page: 1,
    page_size: 25,
    search: "",
    departamento: "",
    asignado_a: "",
    prioridad: "",
    etiqueta: "",
    abierto: "",
    semaforo: "",
    ordering: "-actualizado_en",
  });

  const [selectedCaseId, setSelectedCaseId] = useState<number | null>(null);
  const [caseFormOpen, setCaseFormOpen] = useState(false);
  const [editingCase, setEditingCase] = useState<Case | null>(null);
  const [configOpen, setConfigOpen] = useState(false);

  // Abrir caso si viene por ?caso=ID desde la Ficha 360° de Contacto
  useEffect(() => {
    const param = searchParams.get("caso");
    if (param) {
      const id = Number(param);
      if (Number.isFinite(id) && id > 0) {
        setSelectedCaseId(id);
      }
    }
  }, [searchParams]);

  const boardsQuery = useQuery({
    queryKey: ["crm", "boards"],
    queryFn: () => listBoards(),
  });

  const boards = boardsQuery.data ?? [];

  useEffect(() => {
    if (selectedBoardId === "" && boards.length > 0) {
      const def = boards.find((b) => b.es_predeterminado) ?? boards[0];
      setSelectedBoardId(def.id);
    }
  }, [boards, selectedBoardId]);

  const activityTypesQuery = useQuery({
    queryKey: ["crm", "activity-types"],
    queryFn: () => listActivityTypes(),
  });

  const departmentsQuery = useQuery({
    queryKey: ["core", "departments"],
    queryFn: () => listDepartments(),
  });

  const usersQuery = useQuery({
    queryKey: ["core", "active-users"],
    queryFn: () => listActiveUsers(),
  });

  const tagsQuery = useQuery({
    queryKey: ["contacts", "tags"],
    queryFn: () => listContactTags(),
  });

  const orgsQuery = useQuery({
    queryKey: ["contacts", "allied-orgs", "options"],
    queryFn: () => listAlliedOrgs({ page_size: 100 }),
  });

  const effectiveFilters: CaseFilters = {
    ...filters,
    tablero: selectedBoardId || undefined,
  };

  const semaphoreQuery = useQuery({
    queryKey: [
      "crm",
      "semaphore-summary",
      selectedBoardId,
      filters.departamento,
      filters.asignado_a,
    ],
    queryFn: () =>
      getSemaphoreSummary({
        tablero: selectedBoardId,
        departamento: filters.departamento,
        asignado_a:
          filters.asignado_a && filters.asignado_a !== "sin_asignar"
            ? filters.asignado_a
            : undefined,
      }),
  });

  const kanbanQuery = useQuery({
    queryKey: ["crm", "kanban", selectedBoardId, effectiveFilters],
    queryFn: () => getBoardKanban(Number(selectedBoardId), effectiveFilters),
    enabled: viewMode === "kanban" && Boolean(selectedBoardId),
  });

  const listQuery = useQuery({
    queryKey: ["crm", "cases-list", effectiveFilters],
    queryFn: () => listCases(effectiveFilters),
    enabled: viewMode === "lista",
  });

  const moveStageMutation = useMutation({
    mutationFn: ({ caseId, targetStageId }: { caseId: number; targetStageId: number }) =>
      moveCaseStage(caseId, { etapa_id: targetStageId }),
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ["crm"] });
      notifySuccess(`${updated.codigo} movido a "${updated.etapa_nombre}".`);
    },
    onError: (err) => notifyError(err, "No se pudo cambiar la etapa del caso."),
  });

  const sem = semaphoreQuery.data;

  const toggleSemaphoreFilter = (val: "vencida" | "hoy" | "futura") => {
    setFilters((prev) => ({
      ...prev,
      semaforo: prev.semaforo === val ? "" : val,
      page: 1,
    }));
  };

  return (
    <Box sx={{ maxWidth: 1440, mx: "auto", display: "flex", flexDirection: "column", gap: 2 }}>
      {/* Header */}
      <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 2 }}>
        <Box>
          <Typography variant="h5" sx={{ fontWeight: 800 }}>
            Tablero de Seguimiento y Casos
          </Typography>
          <Typography variant="body2" color="text.secondary">
            Gestión visual en Kanban, Lista y Calendario con Chatter unificado y Próximas
            Actividades por semáforo.
          </Typography>
        </Box>

        <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center" }}>
          {boardsQuery.isLoading ? (
            <Skeleton variant="rounded" width={210} height={36} />
          ) : (
            <FormControl size="small" sx={{ minWidth: 210 }}>
              <InputLabel>Tablero</InputLabel>
              <Select
                label="Tablero"
                value={selectedBoardId}
                onChange={(e) => {
                  const raw = String(e.target.value);
                  setSelectedBoardId(raw === "" ? "" : Number(raw));
                  setFilters((f) => ({ ...f, page: 1 }));
                }}
              >
                {viewMode !== "kanban" && <MenuItem value="">Todos los tableros</MenuItem>}
                {boards.map((b) => (
                  <MenuItem key={b.id} value={b.id}>
                    {b.nombre}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
          )}

          {canEdit && (
            <Button
              variant="outlined"
              size="small"
              startIcon={<Settings size={15} />}
              onClick={() => setConfigOpen(true)}
            >
              Configurar
            </Button>
          )}
          {canCreate && (
            <Button
              variant="contained"
              size="small"
              startIcon={<Plus size={16} />}
              disabled={boards.length === 0}
              onClick={() => {
                setEditingCase(null);
                setCaseFormOpen(true);
              }}
            >
              Nuevo caso
            </Button>
          )}
        </Box>
      </Box>

      {/* Semáforo Strip + View Switcher */}
      <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 1.5 }}>
        <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center" }}>
          {semaphoreQuery.isLoading ? (
            <Skeleton variant="rounded" width={340} height={30} />
          ) : (
            <>
              <Chip
                size="small"
                color="error"
                variant={filters.semaforo === "vencida" ? "filled" : "outlined"}
                icon={<AlertCircle size={14} />}
                label={`Vencidas: ${sem?.vencidas ?? 0}`}
                onClick={() => toggleSemaphoreFilter("vencida")}
              />
              <Chip
                size="small"
                color="warning"
                variant={filters.semaforo === "hoy" ? "filled" : "outlined"}
                icon={<CalendarClock size={14} />}
                label={`Hoy: ${sem?.hoy ?? 0}`}
                onClick={() => toggleSemaphoreFilter("hoy")}
              />
              <Chip
                size="small"
                color="success"
                variant={filters.semaforo === "futura" ? "filled" : "outlined"}
                icon={<CalendarCheck size={14} />}
                label={`Programadas: ${sem?.futuras ?? 0}`}
                onClick={() => toggleSemaphoreFilter("futura")}
              />
              <Chip
                size="small"
                variant="outlined"
                label={`Pendientes: ${sem?.total_pendientes ?? 0}`}
              />
            </>
          )}
        </Box>

        <ToggleButtonGroup
          size="small"
          exclusive
          value={viewMode}
          onChange={(_, val: ViewMode | null) => {
            if (!val) return;
            setViewMode(val);
            if (val === "kanban" && selectedBoardId === "" && boards.length > 0) {
              setSelectedBoardId((boards.find((b) => b.es_predeterminado) ?? boards[0]).id);
            }
          }}
        >
          <ToggleButton value="kanban" sx={{ gap: 0.75, px: 1.5 }}>
            <KanbanSquare size={15} /> Kanban
          </ToggleButton>
          <ToggleButton value="lista" sx={{ gap: 0.75, px: 1.5 }}>
            <List size={15} /> Lista
          </ToggleButton>
          <ToggleButton value="calendario" sx={{ gap: 0.75, px: 1.5 }}>
            <Calendar size={15} /> Calendario
          </ToggleButton>
          <ToggleButton value="actividades" sx={{ gap: 0.75, px: 1.5 }}>
            <CalendarClock size={15} /> Actividades
          </ToggleButton>
        </ToggleButtonGroup>
      </Box>

      {/* Filtros */}
      {viewMode !== "actividades" && (
        <Card variant="outlined" sx={{ p: 1.75 }}>
          <Box sx={{ display: "flex", gap: 1.25, flexWrap: "wrap", alignItems: "center" }}>
            <TextField
              size="small"
              placeholder="Buscar código, título, contacto u organización..."
              value={filters.search ?? ""}
              onChange={(e) => setFilters((f) => ({ ...f, search: e.target.value, page: 1 }))}
              sx={{ minWidth: 240, flex: 1 }}
              slotProps={{
                input: {
                  startAdornment: <Search size={15} style={{ marginRight: 8, opacity: 0.6 }} />,
                },
              }}
            />

            <FormControl size="small" sx={{ minWidth: 155 }}>
              <InputLabel>Área</InputLabel>
              <Select
                label="Área"
                value={filters.departamento ?? ""}
                onChange={(e) => {
                  const raw = String(e.target.value);
                  setFilters((f) => ({
                    ...f,
                    departamento: raw === "" ? "" : Number(raw),
                    page: 1,
                  }));
                }}
              >
                <MenuItem value="">Todas</MenuItem>
                {(departmentsQuery.data ?? []).map((d) => (
                  <MenuItem key={d.id} value={d.id}>
                    {d.nombre}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>

            <FormControl size="small" sx={{ minWidth: 170 }}>
              <InputLabel>Responsable</InputLabel>
              <Select
                label="Responsable"
                value={filters.asignado_a ?? ""}
                onChange={(e) =>
                  setFilters((f) => ({ ...f, asignado_a: e.target.value, page: 1 }))
                }
              >
                <MenuItem value="">Todos</MenuItem>
                <MenuItem value="me">Mis casos</MenuItem>
                <MenuItem value="sin_asignar">Sin asignar</MenuItem>
                {(usersQuery.data ?? []).map((u) => (
                  <MenuItem key={u.id} value={String(u.id)}>
                    {u.nombre_completo || u.email}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>

            <FormControl size="small" sx={{ minWidth: 135 }}>
              <InputLabel>Prioridad</InputLabel>
              <Select
                label="Prioridad"
                value={filters.prioridad ?? ""}
                onChange={(e) =>
                  setFilters((f) => ({ ...f, prioridad: e.target.value, page: 1 }))
                }
              >
                <MenuItem value="">Todas</MenuItem>
                {Object.entries(PRIORIDAD_META).map(([k, m]) => (
                  <MenuItem key={k} value={k}>
                    {m.label}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>

            <FormControl size="small" sx={{ minWidth: 145 }}>
              <InputLabel>Semáforo</InputLabel>
              <Select
                label="Semáforo"
                value={filters.semaforo ?? ""}
                onChange={(e) =>
                  setFilters((f) => ({
                    ...f,
                    semaforo: e.target.value as CaseFilters["semaforo"],
                    page: 1,
                  }))
                }
              >
                <MenuItem value="">Todos</MenuItem>
                <MenuItem value="vencida">Vencidas</MenuItem>
                <MenuItem value="hoy">Hoy</MenuItem>
                <MenuItem value="futura">Programadas</MenuItem>
                <MenuItem value="sin_actividades">Sin actividades</MenuItem>
              </Select>
            </FormControl>

            <FormControl size="small" sx={{ minWidth: 130 }}>
              <InputLabel>Estado</InputLabel>
              <Select
                label="Estado"
                value={filters.abierto ?? ""}
                onChange={(e) =>
                  setFilters((f) => ({
                    ...f,
                    abierto: e.target.value as CaseFilters["abierto"],
                    page: 1,
                  }))
                }
              >
                <MenuItem value="">Todos</MenuItem>
                <MenuItem value="true">Abiertos</MenuItem>
                <MenuItem value="false">Cerrados</MenuItem>
              </Select>
            </FormControl>
          </Box>
        </Card>
      )}

      {boardsQuery.isError && (
        <Alert severity="error">No se pudieron cargar los tableros de seguimiento.</Alert>
      )}

      {!boardsQuery.isLoading && boards.length === 0 && (
        <Alert severity="info">
          No hay tableros configurados aún.{" "}
          {canEdit && "Usa el botón Configurar para crear tu primer tablero y etapas."}
        </Alert>
      )}

      {/* Vistas */}
      {viewMode === "kanban" && Boolean(selectedBoardId) && (
        <KanbanView
          kanban={kanbanQuery.data}
          isLoading={kanbanQuery.isLoading}
          canEdit={canEdit}
          onSelectCase={(id) => setSelectedCaseId(id)}
          onMoveStage={(item, targetStageId) =>
            moveStageMutation.mutate({ caseId: item.id, targetStageId })
          }
        />
      )}

      {viewMode === "lista" && (
        <CaseListView
          data={listQuery.data}
          isLoading={listQuery.isLoading}
          isError={listQuery.isError}
          error={listQuery.error}
          filters={effectiveFilters}
          onFiltersChange={(updater) => setFilters((prev) => updater(prev))}
          onSelectCase={(id) => setSelectedCaseId(id)}
        />
      )}

      {viewMode === "calendario" && (
        <CalendarView
          filters={effectiveFilters}
          onSelectCase={(id) => setSelectedCaseId(id)}
        />
      )}

      {viewMode === "actividades" && (
        <ActivitiesView
          tablero={selectedBoardId}
          asignadoA={filters.asignado_a}
          canEdit={canEdit}
          onSelectCase={(id) => setSelectedCaseId(id)}
        />
      )}

      <CaseDetailDrawer
        caseId={selectedCaseId}
        onClose={() => setSelectedCaseId(null)}
        boards={boards}
        activityTypes={activityTypesQuery.data ?? []}
        departments={departmentsQuery.data ?? []}
        users={usersQuery.data ?? []}
        canEdit={canEdit}
        canDelete={canDelete}
        onEditCase={(c) => {
          setEditingCase(c);
          setCaseFormOpen(true);
        }}
      />

      <CaseFormDialog
        open={caseFormOpen}
        onClose={() => setCaseFormOpen(false)}
        editingCase={editingCase}
        boards={boards}
        defaultBoardId={selectedBoardId ? Number(selectedBoardId) : undefined}
        alliedOrgs={orgsQuery.data?.results ?? []}
        departments={departmentsQuery.data ?? []}
        users={usersQuery.data ?? []}
        tags={tagsQuery.data?.results ?? []}
        onSaved={(saved) => setSelectedCaseId(saved.id)}
      />

      <BoardConfigDialog
        open={configOpen}
        onClose={() => setConfigOpen(false)}
        boards={boards}
        selectedBoardId={selectedBoardId ? Number(selectedBoardId) : undefined}
        activityTypes={activityTypesQuery.data ?? []}
        departments={departmentsQuery.data ?? []}
        canDelete={canDelete}
      />
    </Box>
  );
}
