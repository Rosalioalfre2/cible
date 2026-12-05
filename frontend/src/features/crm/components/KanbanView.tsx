"use client";

import { useState } from "react";
import {
  DndContext,
  DragOverlay,
  KeyboardSensor,
  PointerSensor,
  closestCorners,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragStartEvent,
} from "@dnd-kit/core";
import { CSS } from "@dnd-kit/utilities";
import {
  Box,
  Card,
  CardContent,
  Chip,
  IconButton,
  Menu,
  MenuItem,
  Skeleton,
  Tooltip,
  Typography,
} from "@mui/material";
import { Building2, GripVertical, MoreVertical, User } from "lucide-react";
import { formatDate } from "@/utils/format";
import { PRIORIDAD_META } from "../constants";
import type { BoardStage, Case, KanbanBoardResponse } from "../types";
import { SemaphoreChip } from "./SemaphoreChip";

interface KanbanViewProps {
  kanban?: KanbanBoardResponse;
  isLoading: boolean;
  canEdit: boolean;
  onSelectCase: (caseId: number) => void;
  onMoveStage: (caseItem: Case, targetStageId: number) => void;
}

function CaseCardContent({
  item,
  stages,
  canEdit,
  onSelect,
  onMoveStage,
  isOverlay = false,
}: {
  item: Case;
  stages: BoardStage[];
  canEdit: boolean;
  onSelect?: () => void;
  onMoveStage?: (targetStageId: number) => void;
  isOverlay?: boolean;
}) {
  const [menuAnchor, setMenuAnchor] = useState<null | HTMLElement>(null);
  const prio = PRIORIDAD_META[item.prioridad ?? "media"];

  return (
    <Card
      variant="outlined"
      onClick={onSelect}
      sx={{
        cursor: onSelect ? "pointer" : "grabbing",
        borderLeft: 4,
        borderLeftColor: item.etapa_color || "primary.main",
        boxShadow: isOverlay ? 8 : undefined,
        "&:hover": onSelect ? { borderColor: "primary.main" } : undefined,
      }}
    >
      <CardContent sx={{ p: 1.5, "&:last-child": { pb: 1.5 }, display: "flex", flexDirection: "column", gap: 1 }}>
        <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 0.5 }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}>
            {canEdit && <GripVertical size={14} style={{ opacity: 0.45 }} />}
            <Typography variant="caption" sx={{ fontWeight: 750, color: "text.secondary" }}>
              {item.codigo}
            </Typography>
          </Box>
          <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}>
            <Chip size="small" color={prio.color} label={prio.label} sx={{ height: 20, fontSize: 10 }} />
            {canEdit && onMoveStage && (
              <>
                <IconButton
                  size="small"
                  onClick={(e) => {
                    e.stopPropagation();
                    setMenuAnchor(e.currentTarget);
                  }}
                >
                  <MoreVertical size={14} />
                </IconButton>
                <Menu
                  anchorEl={menuAnchor}
                  open={Boolean(menuAnchor)}
                  onClose={() => setMenuAnchor(null)}
                  onClick={(e) => e.stopPropagation()}
                >
                  {stages
                    .filter((s) => s.id !== item.etapa)
                    .map((s) => (
                      <MenuItem
                        key={s.id}
                        onClick={() => {
                          setMenuAnchor(null);
                          onMoveStage(s.id);
                        }}
                      >
                        Mover a: {s.nombre}
                      </MenuItem>
                    ))}
                </Menu>
              </>
            )}
          </Box>
        </Box>

        <Typography variant="body2" sx={{ fontWeight: 700, lineHeight: 1.3 }}>
          {item.titulo}
        </Typography>

        <Box sx={{ display: "flex", flexDirection: "column", gap: 0.25 }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 0.6, color: "text.secondary" }}>
            <User size={13} />
            <Typography variant="caption" noWrap>
              {item.contacto_nombre}
            </Typography>
          </Box>
          {item.organizacion_aliada_nombre && (
            <Box sx={{ display: "flex", alignItems: "center", gap: 0.6, color: "text.secondary" }}>
              <Building2 size={13} />
              <Typography variant="caption" noWrap>
                {item.organizacion_aliada_nombre}
              </Typography>
            </Box>
          )}
        </Box>

        {item.etiquetas_detalle.length > 0 && (
          <Box sx={{ display: "flex", gap: 0.5, flexWrap: "wrap" }}>
            {item.etiquetas_detalle.slice(0, 3).map((t) => (
              <Chip
                key={t.id}
                size="small"
                label={t.nombre}
                variant="outlined"
                sx={{
                  height: 19,
                  fontSize: 10,
                  bgcolor: t.color ? `${t.color}22` : undefined,
                  borderColor: t.color || undefined,
                }}
              />
            ))}
          </Box>
        )}

        <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 0.5, pt: 0.25 }}>
          <SemaphoreChip
            semaforo={item.semaforo_actividad}
            proximaActividad={item.proxima_actividad}
          />
          {item.fecha_limite && (
            <Tooltip title="Fecha límite del caso">
              <Typography variant="caption" color="text.secondary">
                Lím: {formatDate(item.fecha_limite)}
              </Typography>
            </Tooltip>
          )}
        </Box>

        {(item.asignado_a_nombre || item.departamento_nombre) && (
          <Typography variant="caption" color="text.secondary" noWrap>
            {[item.departamento_nombre, item.asignado_a_nombre].filter(Boolean).join(" · ")}
          </Typography>
        )}
      </CardContent>
    </Card>
  );
}

function DraggableCaseCard({
  item,
  stages,
  canEdit,
  onSelect,
  onMoveStage,
}: {
  item: Case;
  stages: BoardStage[];
  canEdit: boolean;
  onSelect: () => void;
  onMoveStage: (targetStageId: number) => void;
}) {
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
    id: `case-${item.id}`,
    data: { caseItem: item },
    disabled: !canEdit,
  });

  const style = {
    transform: CSS.Translate.toString(transform),
    opacity: isDragging ? 0.35 : 1,
  };

  return (
    <Box ref={setNodeRef} style={style} {...listeners} {...attributes}>
      <CaseCardContent
        item={item}
        stages={stages}
        canEdit={canEdit}
        onSelect={onSelect}
        onMoveStage={onMoveStage}
      />
    </Box>
  );
}

function DroppableColumn({
  stage,
  cases,
  allStages,
  canEdit,
  onSelectCase,
  onMoveStage,
}: {
  stage: BoardStage;
  cases: Case[];
  allStages: BoardStage[];
  canEdit: boolean;
  onSelectCase: (id: number) => void;
  onMoveStage: (item: Case, stageId: number) => void;
}) {
  const { setNodeRef, isOver } = useDroppable({
    id: `stage-${stage.id}`,
    data: { stageId: stage.id },
  });

  return (
    <Box
      ref={setNodeRef}
      sx={{
        minWidth: 300,
        maxWidth: 320,
        flex: "0 0 305px",
        display: "flex",
        flexDirection: "column",
        bgcolor: isOver ? "action.hover" : "background.paper",
        border: 1,
        borderColor: isOver ? "primary.main" : "divider",
        borderRadius: 2,
        overflow: "hidden",
        maxHeight: "calc(100vh - 290px)",
      }}
    >
      <Box
        sx={{
          p: 1.5,
          borderTop: 4,
          borderTopColor: stage.color || "primary.main",
          borderBottom: 1,
          borderBottomColor: "divider",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: 1,
        }}
      >
        <Box sx={{ minWidth: 0 }}>
          <Typography variant="subtitle2" noWrap sx={{ fontWeight: 750 }}>
            {stage.nombre}
          </Typography>
          <Typography variant="caption" color="text.secondary">
            {stage.sla_horas ? `SLA ${stage.sla_horas}h` : "Sin SLA"}
            {stage.es_cierre_exitoso ? " · Cierre éxito" : ""}
            {stage.es_cierre_descartado ? " · Descartado" : ""}
          </Typography>
        </Box>
        <Chip size="small" label={cases.length} sx={{ fontWeight: 700 }} />
      </Box>

      <Box sx={{ p: 1.25, overflowY: "auto", display: "flex", flexDirection: "column", gap: 1.25, flex: 1 }}>
        {cases.length === 0 ? (
          <Typography
            variant="caption"
            color="text.secondary"
            sx={{ py: 4, textAlign: "center", display: "block" }}
          >
            Sin casos en esta etapa
          </Typography>
        ) : (
          cases.map((c) => (
            <DraggableCaseCard
              key={c.id}
              item={c}
              stages={allStages}
              canEdit={canEdit}
              onSelect={() => onSelectCase(c.id)}
              onMoveStage={(targetStageId) => onMoveStage(c, targetStageId)}
            />
          ))
        )}
      </Box>
    </Box>
  );
}

export function KanbanView({
  kanban,
  isLoading,
  canEdit,
  onSelectCase,
  onMoveStage,
}: KanbanViewProps) {
  const [activeCase, setActiveCase] = useState<Case | null>(null);

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor),
  );

  if (isLoading) {
    return (
      <Box sx={{ display: "flex", gap: 2, overflowX: "auto", pb: 1 }}>
        {Array.from({ length: 4 }).map((_, i) => (
          <Skeleton key={i} variant="rounded" width={305} height={420} sx={{ flexShrink: 0 }} />
        ))}
      </Box>
    );
  }

  const columns = kanban?.columnas ?? [];
  const allStages = columns.map((c) => c.etapa);

  if (columns.length === 0) {
    return (
      <Card variant="outlined" sx={{ p: 4, textAlign: "center" }}>
        <Typography variant="body2" color="text.secondary">
          Este tablero aún no tiene etapas activas configuradas.
        </Typography>
      </Card>
    );
  }

  const handleDragStart = (event: DragStartEvent) => {
    const item = event.active.data.current?.caseItem as Case | undefined;
    if (item) setActiveCase(item);
  };

  const handleDragEnd = (event: DragEndEvent) => {
    setActiveCase(null);
    const { active, over } = event;
    if (!over) return;
    const item = active.data.current?.caseItem as Case | undefined;
    if (!item) return;

    const overId = String(over.id);
    if (overId.startsWith("stage-")) {
      const targetStageId = Number(overId.replace("stage-", ""));
      if (targetStageId && targetStageId !== item.etapa) {
        onMoveStage(item, targetStageId);
      }
    }
  };

  return (
    <DndContext
      sensors={sensors}
      collisionDetection={closestCorners}
      onDragStart={handleDragStart}
      onDragEnd={handleDragEnd}
    >
      <Box sx={{ display: "flex", gap: 2, overflowX: "auto", pb: 1.5, alignItems: "flex-start" }}>
        {columns.map((col) => (
          <DroppableColumn
            key={col.etapa.id}
            stage={col.etapa}
            cases={col.casos}
            allStages={allStages}
            canEdit={canEdit}
            onSelectCase={onSelectCase}
            onMoveStage={onMoveStage}
          />
        ))}
      </Box>

      <DragOverlay>
        {activeCase ? (
          <Box sx={{ width: 290 }}>
            <CaseCardContent item={activeCase} stages={allStages} canEdit={false} isOverlay />
          </Box>
        ) : null}
      </DragOverlay>
    </DndContext>
  );
}
