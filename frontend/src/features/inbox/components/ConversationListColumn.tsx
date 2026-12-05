"use client";

import { useState } from "react";
import {
  Avatar,
  Badge,
  Box,
  Button,
  Chip,
  Collapse,
  Divider,
  FormControl,
  IconButton,
  InputAdornment,
  InputLabel,
  List,
  ListItemButton,
  MenuItem,
  Pagination,
  Select,
  Skeleton,
  Tab,
  Tabs,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import {
  AlertTriangle,
  BotOff,
  Clock,
  Filter,
  MessageSquarePlus,
  RefreshCw,
  Search,
  Wifi,
  WifiOff,
  Zap,
} from "lucide-react";
import { ChannelIcon } from "@/features/channels/components/ChannelIcon";
import { CHANNEL_TYPE_META, type ChannelTipo } from "@/features/channels/types";
import { formatDateTime } from "@/utils/format";
import {
  ESTADO_META,
  PRIORIDAD_META,
  parseSlaEstado,
  parseVentana24h,
  type ChannelItem,
  type Conversation,
  type ConversationEstado,
  type ConversationPrioridad,
  type DepartmentItem,
  type InboxFilters,
  type InboxResumen,
  type ScopeFilter,
  type SseConnectionStatus,
} from "../types";

interface ConversationListColumnProps {
  conversations: Conversation[];
  totalPages: number;
  totalCount: number;
  loading: boolean;
  resumen: InboxResumen | undefined;
  resumenLoading: boolean;
  filters: InboxFilters;
  onFiltersChange: (patch: Partial<InboxFilters>) => void;
  selectedId: number | null;
  onSelect: (conv: Conversation) => void;
  channels: ChannelItem[];
  departments: DepartmentItem[];
  sseStatus: SseConnectionStatus;
  canCreate: boolean;
  onOpenNew: () => void;
  onOpenQuickReplies: () => void;
  onRefresh: () => void;
}

export function ConversationListColumn({
  conversations,
  totalPages,
  totalCount,
  loading,
  resumen,
  resumenLoading,
  filters,
  onFiltersChange,
  selectedId,
  onSelect,
  channels,
  departments,
  sseStatus,
  canCreate,
  onOpenNew,
  onOpenQuickReplies,
  onRefresh,
}: ConversationListColumnProps) {
  const [showAdvancedFilters, setShowAdvancedFilters] = useState(false);

  const activeAdvancedCount = [
    filters.estado,
    filters.canal,
    filters.departamento,
    filters.prioridad,
    filters.bot_pausado,
    filters.sla_incumplido,
  ].filter(Boolean).length;

  // Un chip por tipo de canal existente; los dos WhatsApp se agrupan en uno.
  const channelGroups = Array.from(
    channels.reduce((acc, ch) => {
      const wa = ch.tipo === "whatsapp_cloud" || ch.tipo === "whatsapp_qr";
      const key = wa ? "whatsapp_cloud,whatsapp_qr" : ch.tipo;
      if (!acc.has(key)) {
        const meta = CHANNEL_TYPE_META[ch.tipo as ChannelTipo];
        acc.set(key, { value: key, icon: ch.tipo, label: wa ? "WhatsApp" : (meta?.shortLabel ?? ch.tipo) });
      }
      return acc;
    }, new Map<string, { value: string; icon: string; label: string }>()).values(),
  );

  const sseChipProps =
    sseStatus === "connected"
      ? { color: "success" as const, label: "En vivo", icon: <Wifi size={12} /> }
      : sseStatus === "reconnecting" || sseStatus === "connecting"
        ? { color: "warning" as const, label: "Conectando...", icon: <Wifi size={12} /> }
        : { color: "default" as const, label: "Sin conexión", icon: <WifiOff size={12} /> };

  return (
    <Box
      sx={{
        display: "flex",
        flexDirection: "column",
        height: "100%",
        borderRight: { lg: 1 },
        borderColor: "divider",
        bgcolor: "background.paper",
        minWidth: 0,
      }}
    >
      {/* Top Header */}
      <Box sx={{ p: 1.5, display: "flex", flexDirection: "column", gap: 1.25 }}>
        <Box sx={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 1 }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 1, minWidth: 0 }}>
            <Typography variant="subtitle1" noWrap sx={{ fontWeight: 800 }}>
              Bandeja
            </Typography>
            <Tooltip title="Estado de actualizaciones en tiempo real (SSE /api/inbox/stream/)">
              <Chip
                size="small"
                variant="outlined"
                color={sseChipProps.color}
                icon={sseChipProps.icon}
                label={sseChipProps.label}
                sx={{ height: 22, fontSize: 11 }}
              />
            </Tooltip>
          </Box>

          <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}>
            <Tooltip title="Respuestas rápidas (/atajos)">
              <IconButton size="small" onClick={onOpenQuickReplies}>
                <Zap size={16} />
              </IconButton>
            </Tooltip>
            <Tooltip title="Refrescar conversaciones">
              <IconButton size="small" onClick={onRefresh}>
                <RefreshCw size={16} />
              </IconButton>
            </Tooltip>
            {canCreate && (
              <Tooltip title="Nueva conversación">
                <IconButton size="small" color="primary" onClick={onOpenNew}>
                  <MessageSquarePlus size={17} />
                </IconButton>
              </Tooltip>
            )}
          </Box>
        </Box>

        {/* Resumen mini KPI strip */}
        {resumenLoading ? (
          <Skeleton variant="rounded" height={26} />
        ) : (
          resumen && (
            <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap" }}>
              <Chip
                size="small"
                label={`Abiertas: ${resumen.abiertas}`}
                color={filters.estado === "abierta" ? "success" : "default"}
                variant={filters.estado === "abierta" ? "filled" : "outlined"}
                onClick={() =>
                  onFiltersChange({
                    estado: filters.estado === "abierta" ? "" : "abierta",
                    page: 1,
                  })
                }
                sx={{ height: 22, fontSize: 11 }}
              />
              <Chip
                size="small"
                label={`No leídos: ${resumen.con_no_leidos}`}
                variant="outlined"
                color={resumen.con_no_leidos > 0 ? "primary" : "default"}
                sx={{ height: 22, fontSize: 11 }}
              />
              {resumen.sla_incumplido > 0 && (
                <Chip
                  size="small"
                  color="error"
                  variant={filters.sla_incumplido === "true" ? "filled" : "outlined"}
                  label={`SLA: ${resumen.sla_incumplido}`}
                  onClick={() =>
                    onFiltersChange({
                      sla_incumplido: filters.sla_incumplido === "true" ? "" : "true",
                      page: 1,
                    })
                  }
                  sx={{ height: 22, fontSize: 11 }}
                />
              )}
              {resumen.bot_pausado > 0 && (
                <Chip
                  size="small"
                  color="warning"
                  variant={filters.bot_pausado === "true" ? "filled" : "outlined"}
                  label={`Bot pausado: ${resumen.bot_pausado}`}
                  onClick={() =>
                    onFiltersChange({
                      bot_pausado: filters.bot_pausado === "true" ? "" : "true",
                      page: 1,
                    })
                  }
                  sx={{ height: 22, fontSize: 11 }}
                />
              )}
            </Box>
          )
        )}

        {/* Search + Filter toggle */}
        <Box sx={{ display: "flex", gap: 0.75 }}>
          <TextField
            size="small"
            fullWidth
            placeholder="Buscar contacto, teléfono o texto..."
            value={filters.search}
            onChange={(e) => onFiltersChange({ search: e.target.value, page: 1 })}
            slotProps={{
              input: {
                startAdornment: (
                  <InputAdornment position="start">
                    <Search size={15} />
                  </InputAdornment>
                ),
                sx: { fontSize: 13 },
              },
            }}
          />
          <Tooltip title="Filtros avanzados">
            <Badge badgeContent={activeAdvancedCount} color="primary">
              <IconButton
                size="small"
                color={showAdvancedFilters || activeAdvancedCount > 0 ? "primary" : "default"}
                onClick={() => setShowAdvancedFilters((v) => !v)}
                sx={{ border: 1, borderColor: "divider", borderRadius: 2 }}
              >
                <Filter size={16} />
              </IconButton>
            </Badge>
          </Tooltip>
        </Box>

        {/* Scope tabs */}
        <Tabs
          value={filters.scope}
          onChange={(_, v: ScopeFilter) => onFiltersChange({ scope: v, page: 1 })}
          variant="fullWidth"
          sx={{ minHeight: 34, "& .MuiTab-root": { minHeight: 34, py: 0.5, fontSize: 12 } }}
        >
          <Tab value="todas" label={`Todas (${totalCount})`} />
          <Tab value="mias" label={`Mías (${resumen?.mias ?? 0})`} />
          <Tab value="sin_asignar" label={`Sin asignar (${resumen?.sin_asignar ?? 0})`} />
        </Tabs>

        {/* Filtro rápido por tipo de canal (WhatsApp, Facebook, etc.) */}
        <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap", py: 1 }}>
          <Chip
            size="small"
            label="Todos los canales"
            color={filters.tipo_canal === "" ? "primary" : "default"}
            variant={filters.tipo_canal === "" ? "filled" : "outlined"}
            onClick={() => onFiltersChange({ tipo_canal: "", page: 1 })}
          />
          {channelGroups.map((g) => (
            <Chip
              key={g.value}
              size="small"
              icon={<ChannelIcon tipo={g.icon} size={12} />}
              label={g.label}
              color={filters.tipo_canal === g.value ? "primary" : "default"}
              variant={filters.tipo_canal === g.value ? "filled" : "outlined"}
              onClick={() => onFiltersChange({ tipo_canal: g.value, page: 1 })}
            />
          ))}
        </Box>

        {/* Collapsible Advanced Filters */}
        <Collapse in={showAdvancedFilters}>
          <Box sx={{ pt: 1, display: "flex", flexDirection: "column", gap: 1.25 }}>
            <Box sx={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 1 }}>
              <FormControl size="small" fullWidth>
                <InputLabel>Estado</InputLabel>
                <Select
                  label="Estado"
                  value={filters.estado}
                  onChange={(e) =>
                    onFiltersChange({ estado: e.target.value as ConversationEstado | "", page: 1 })
                  }
                >
                  <MenuItem value="">Todos</MenuItem>
                  {(Object.keys(ESTADO_META) as ConversationEstado[]).map((est) => (
                    <MenuItem key={est} value={est}>
                      {ESTADO_META[est].label}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>

              <FormControl size="small" fullWidth>
                <InputLabel>Prioridad</InputLabel>
                <Select
                  label="Prioridad"
                  value={filters.prioridad}
                  onChange={(e) =>
                    onFiltersChange({
                      prioridad: e.target.value as ConversationPrioridad | "",
                      page: 1,
                    })
                  }
                >
                  <MenuItem value="">Todas</MenuItem>
                  {(Object.keys(PRIORIDAD_META) as ConversationPrioridad[]).map((p) => (
                    <MenuItem key={p} value={p}>
                      {PRIORIDAD_META[p].label}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>
            </Box>

            <Box sx={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 1 }}>
              <FormControl size="small" fullWidth>
                <InputLabel>Canal</InputLabel>
                <Select
                  label="Canal"
                  value={filters.canal}
                  onChange={(e) => {
                    const val = String(e.target.value);
                    onFiltersChange({ canal: val === "" ? "" : Number(val), page: 1 });
                  }}
                >
                  <MenuItem value="">Todos</MenuItem>
                  {channels.map((ch) => (
                    <MenuItem key={ch.id} value={ch.id}>
                      {ch.nombre}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>

              <FormControl size="small" fullWidth>
                <InputLabel>Área</InputLabel>
                <Select
                  label="Área"
                  value={filters.departamento}
                  onChange={(e) => {
                    const val = String(e.target.value);
                    onFiltersChange({ departamento: val === "" ? "" : Number(val), page: 1 });
                  }}
                >
                  <MenuItem value="">Todas</MenuItem>
                  {departments.map((d) => (
                    <MenuItem key={d.id} value={d.id}>
                      {d.nombre}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>
            </Box>

            {activeAdvancedCount > 0 && (
              <Button
                size="small"
                variant="text"
                onClick={() =>
                  onFiltersChange({
                    estado: "",
                    tipo_canal: "",
                    canal: "",
                    departamento: "",
                    prioridad: "",
                    bot_pausado: "",
                    sla_incumplido: "",
                    page: 1,
                  })
                }
              >
                Limpiar filtros ({activeAdvancedCount})
              </Button>
            )}
          </Box>
        </Collapse>
      </Box>

      <Divider />

      {/* Conversation List */}
      <Box sx={{ flex: 1, overflowY: "auto" }}>
        {loading ? (
          <Box sx={{ p: 1.5, display: "flex", flexDirection: "column", gap: 1.25 }}>
            {Array.from({ length: 7 }).map((_, i) => (
              <Box key={i} sx={{ display: "flex", gap: 1.25, alignItems: "center" }}>
                <Skeleton variant="circular" width={40} height={40} />
                <Box sx={{ flex: 1 }}>
                  <Skeleton variant="text" width="70%" height={20} />
                  <Skeleton variant="text" width="95%" height={16} />
                </Box>
              </Box>
            ))}
          </Box>
        ) : conversations.length === 0 ? (
          <Box sx={{ p: 4, textAlign: "center" }}>
            <Typography variant="body2" color="text.secondary">
              No hay conversaciones que coincidan con los filtros actuales.
            </Typography>
          </Box>
        ) : (
          <List disablePadding>
            {conversations.map((conv) => {
              const selected = conv.id === selectedId;
              const estadoMeta = ESTADO_META[conv.estado ?? "abierta"];
              const sla = parseSlaEstado(conv.sla_estado);
              const ventana = parseVentana24h(conv.ventana_24h);
              const displayName = conv.contacto_nombre || conv.contacto_telefono || conv.contacto_external_id;

              return (
                <Box key={conv.id}>
                  <ListItemButton
                    selected={selected}
                    onClick={() => onSelect(conv)}
                    sx={{
                      alignItems: "flex-start",
                      py: 1.35,
                      px: 1.5,
                      gap: 1.25,
                      borderLeft: 3,
                      borderLeftColor: selected ? "primary.main" : "transparent",
                    }}
                  >
                    <Badge
                      overlap="circular"
                      anchorOrigin={{ vertical: "bottom", horizontal: "right" }}
                      badgeContent={
                        <Box
                          sx={{
                            bgcolor: "background.paper",
                            borderRadius: "50%",
                            p: 0.25,
                            display: "flex",
                            border: 1,
                            borderColor: "divider",
                          }}
                        >
                          <ChannelIcon tipo={conv.canal_tipo} size={11} />
                        </Box>
                      }
                    >
                      <Avatar
                        src={conv.contacto_avatar_url || undefined}
                        sx={{ width: 38, height: 38, fontSize: 13, fontWeight: 700, bgcolor: "primary.main" }}
                      >
                        {displayName.slice(0, 2).toUpperCase()}
                      </Avatar>
                    </Badge>

                    <Box sx={{ flex: 1, minWidth: 0 }}>
                      <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 0.75 }}>
                        <Typography
                          variant="body2"
                          noWrap
                          sx={{ fontWeight: conv.no_leidos > 0 ? 800 : 650 }}
                        >
                          {displayName}
                        </Typography>
                        <Typography variant="caption" color="text.secondary" sx={{ fontSize: 10.5, flexShrink: 0 }}>
                          {conv.ultimo_mensaje_en
                            ? formatDateTime(conv.ultimo_mensaje_en)
                            : formatDateTime(conv.creado_en)}
                        </Typography>
                      </Box>

                      <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 1, mt: 0.25 }}>
                        <Typography
                          variant="caption"
                          color={conv.no_leidos > 0 ? "text.primary" : "text.secondary"}
                          noWrap
                          sx={{ fontWeight: conv.no_leidos > 0 ? 600 : 400 }}
                        >
                          {conv.ultimo_mensaje_texto || conv.asunto || "Sin mensajes aún"}
                        </Typography>
                        {conv.no_leidos > 0 && (
                          <Chip
                            size="small"
                            color="primary"
                            label={conv.no_leidos}
                            sx={{ height: 18, minWidth: 22, fontSize: 10.5, fontWeight: 700 }}
                          />
                        )}
                      </Box>

                      <Box sx={{ display: "flex", alignItems: "center", gap: 0.5, mt: 0.65, flexWrap: "wrap" }}>
                        <Chip
                          size="small"
                          color={estadoMeta.color}
                          variant="outlined"
                          label={estadoMeta.label}
                          sx={{ height: 18, fontSize: 10 }}
                        />
                        <Typography variant="caption" color="text.secondary" noWrap sx={{ fontSize: 10.5, maxWidth: 110 }}>
                          {conv.canal_nombre}
                        </Typography>
                        {conv.asignado_a_nombre && (
                          <Typography variant="caption" color="text.secondary" noWrap sx={{ fontSize: 10.5, maxWidth: 95 }}>
                            · {conv.asignado_a_nombre}
                          </Typography>
                        )}
                        {conv.bot_pausado_activo && (
                          <Tooltip title="Bot pausado">
                            <Box component="span" sx={{ color: "warning.main", display: "inline-flex" }}>
                              <BotOff size={13} />
                            </Box>
                          </Tooltip>
                        )}
                        {ventana.aplica_ventana && !ventana.abierta && (
                          <Tooltip title="Ventana 24h expirada (requiere plantilla)">
                            <Box component="span" sx={{ color: "error.main", display: "inline-flex" }}>
                              <Clock size={13} />
                            </Box>
                          </Tooltip>
                        )}
                        {(sla.estado === "incumplido" || sla.estado === "en_riesgo") && (
                          <Tooltip title={sla.estado === "incumplido" ? "SLA incumplido" : "SLA en riesgo"}>
                            <Box
                              component="span"
                              sx={{
                                color: sla.estado === "incumplido" ? "error.main" : "warning.main",
                                display: "inline-flex",
                              }}
                            >
                              <AlertTriangle size={13} />
                            </Box>
                          </Tooltip>
                        )}
                      </Box>
                    </Box>
                  </ListItemButton>
                  <Divider />
                </Box>
              );
            })}
          </List>
        )}
      </Box>

      {totalPages > 1 && (
        <>
          <Divider />
          <Box sx={{ p: 1, display: "flex", justifyContent: "center" }}>
            <Pagination
              size="small"
              count={totalPages}
              page={filters.page}
              onChange={(_, p) => onFiltersChange({ page: p })}
            />
          </Box>
        </>
      )}
    </Box>
  );
}
