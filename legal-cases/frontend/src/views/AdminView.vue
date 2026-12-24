<template>
  <div class="space-y-5">
    <!-- Top Header -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <h1 class="text-[20px] font-semibold tracking-[-0.02em] text-[#18181B]">系统管理</h1>
      <div class="flex flex-wrap items-center gap-2">
        <button
          type="button"
          :disabled="downloadingKey !== ''"
          class="h-8.5 px-3.5 rounded-full bg-white border border-zinc-200/90 text-[12px] font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-60 inline-flex items-center gap-1.5 whitespace-nowrap cursor-pointer"
          @click="downloadSystemFile('desktop', '/api/system/desktop-client', '诉讼案件管理系统.exe')"
        >
          <Loader2 v-if="downloadingKey === 'desktop'" class="w-3.5 h-3.5 animate-spin text-[#2563EB]" :stroke-width="1.8" />
          <Monitor v-else class="w-3.5 h-3.5 text-[#2563EB]" :stroke-width="1.8" />
          <span>{{ downloadingKey === 'desktop' ? '下载中...' : '下载桌面端' }}</span>
        </button>
        <button
          type="button"
          :disabled="downloadingKey !== ''"
          class="h-8.5 px-3.5 rounded-full bg-white border border-zinc-200/90 text-[12px] font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-60 inline-flex items-center gap-1.5 whitespace-nowrap cursor-pointer"
          @click="downloadSystemFile('bundle', '/api/system/oa-migration-bundle', 'OA迁移热备包.zip')"
        >
          <Loader2 v-if="downloadingKey === 'bundle'" class="w-3.5 h-3.5 animate-spin text-[#2563EB]" :stroke-width="1.8" />
          <Package v-else class="w-3.5 h-3.5 text-zinc-500" :stroke-width="1.8" />
          <span>{{ downloadingKey === 'bundle' ? '打包中...' : 'OA 迁移包' }}</span>
        </button>
        <button
          type="button"
          :disabled="downloadingKey !== ''"
          class="h-8.5 px-3.5 rounded-full bg-white border border-zinc-200/90 text-[12px] font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-60 inline-flex items-center gap-1.5 whitespace-nowrap cursor-pointer"
          @click="downloadSystemFile('doc', '/api/system/oa-migration-doc', 'OA迁移技术规范.md')"
        >
          <Loader2 v-if="downloadingKey === 'doc'" class="w-3.5 h-3.5 animate-spin text-[#2563EB]" :stroke-width="1.8" />
          <FileText v-else class="w-3.5 h-3.5 text-zinc-500" :stroke-width="1.8" />
          <span>{{ downloadingKey === 'doc' ? '读取中...' : 'OA 迁移文档' }}</span>
        </button>
      </div>
    </div>

    <div v-if="!adminRole" class="bg-white rounded-2xl border border-zinc-200/80 p-10 text-center">
      <ShieldAlert class="w-6 h-6 text-zinc-400 mx-auto mb-2" :stroke-width="1.7" />
      <h2 class="text-[15px] font-semibold text-[#18181B]">仅管理员可操作后台诊断、成员、同步与恢复功能</h2>
    </div>

    <template v-else>
      <!-- 5 Governance Tabs -->
      <div class="bg-white rounded-2xl border border-zinc-200/80 p-2 inline-flex flex-wrap items-center gap-1 shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
        <button
          v-for="t in tabs"
          :key="t.key"
          type="button"
          class="px-3.5 py-1.5 rounded-xl text-[12.5px] font-medium transition cursor-pointer"
          :class="activeTab === t.key ? 'bg-[#2563EB] text-white shadow-xs' : 'text-zinc-600 hover:text-[#18181B] hover:bg-zinc-100'"
          @click="switchTab(t.key)"
        >
          {{ t.label }}
        </button>
      </div>

      <div v-if="loading" class="bg-white rounded-2xl border border-zinc-200/80 py-20 flex flex-col items-center justify-center gap-2 text-zinc-500">
        <Loader2 class="w-5 h-5 animate-spin text-[#2563EB]" :stroke-width="1.8" />
        <span class="text-[13px]">正在加载后台数据...</span>
      </div>

      <!-- TAB 1: Diagnostics & Backups -->
      <template v-else-if="activeTab === 'diag'">
        <div v-if="diag" class="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div class="bg-white rounded-2xl border border-zinc-200/80 p-4">
            <div class="text-[12px] text-zinc-500">完整性与安全</div>
            <div class="mt-2 flex items-center gap-2">
              <span class="w-2 h-2 rounded-full" :class="diag.ok ? 'bg-emerald-500' : 'bg-red-500'"></span>
              <span class="text-[18px] font-semibold text-[#18181B]">{{ diag.ok ? '全部通过' : '存在告警' }}</span>
            </div>
          </div>
          <div class="bg-white rounded-2xl border border-zinc-200/80 p-4">
            <div class="text-[12px] text-zinc-500">数据库体积</div>
            <div class="text-[18px] font-semibold text-[#18181B] mt-2 num-tabular">{{ formatKb(diag.db_size) }}</div>
          </div>
          <div class="bg-white rounded-2xl border border-zinc-200/80 p-4">
            <div class="text-[12px] text-zinc-500">结构版本</div>
            <div class="text-[18px] font-semibold text-[#18181B] mt-2 num-tabular">Schema v{{ diag.schema }}</div>
          </div>
          <div class="bg-white rounded-2xl border border-zinc-200/80 p-4">
            <div class="text-[12px] text-zinc-500">最近启动</div>
            <div class="text-[14px] font-semibold text-[#18181B] mt-2.5 num-tabular">{{ diag.booted_at || '—' }}</div>
          </div>
        </div>

        <div class="grid grid-cols-1 xl:grid-cols-12 gap-4">
          <section class="xl:col-span-4 bg-white rounded-2xl border border-zinc-200/80 p-5 space-y-3">
            <h2 class="text-[14.5px] font-semibold text-[#18181B]">系统巡检</h2>
            <div class="space-y-2">
              <div v-for="(c, idx) in diag?.checks || []" :key="idx" class="p-3 rounded-xl bg-zinc-50 border border-zinc-100 flex items-start justify-between gap-3">
                <div class="min-w-0">
                  <div class="text-[12.5px] font-medium text-[#18181B]">{{ c.name }}</div>
                  <div class="text-[11px] text-zinc-500 mt-0.5 break-all">{{ c.detail }}</div>
                </div>
                <span class="shrink-0 px-2 py-0.5 rounded-full text-[11px] font-medium" :class="c.ok ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'">
                  {{ c.ok ? '正常' : '异常' }}
                </span>
              </div>
            </div>
          </section>

          <section class="xl:col-span-8 bg-white rounded-2xl border border-zinc-200/80 p-5 space-y-4">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <div class="flex items-baseline gap-2">
                <h2 class="text-[14.5px] font-semibold text-[#18181B]">数据库快照与恢复</h2>
                <span class="text-[11.5px] text-zinc-400 num-tabular">{{ backups.length }} 份 · {{ formatKb(backupTotalSize) }}</span>
              </div>
              <button type="button" :disabled="creatingBackup" class="h-8.5 px-3.5 rounded-full bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-[12px] font-medium inline-flex items-center gap-1.5 cursor-pointer" @click="createBackup">
                <DatabaseBackup class="w-3.5 h-3.5" :stroke-width="1.8" />
                <span>{{ creatingBackup ? '生成中...' : '创建快照' }}</span>
              </button>
            </div>

            <div v-if="impactPreview" class="p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-[12px] text-amber-900 space-y-1">
              <div class="flex items-center justify-between font-semibold">
                <span>回滚影响预览：{{ impactPreview.name }}</span>
                <button type="button" class="text-amber-700 hover:underline cursor-pointer" @click="impactPreview = null">关闭</button>
              </div>
              <div>快照记录 {{ impactPreview.snap_count ?? '—' }} 条 / 当前 {{ impactPreview.cur_count ?? '—' }} 条 · 此后新增变更 {{ impactPreview.changes_since ?? 0 }} 条</div>
            </div>

            <div class="overflow-x-auto">
              <table v-col-resize="'cases_admin_bak'" class="w-full text-left border-collapse text-[12px]">
                <thead>
                  <tr class="bg-zinc-50 border-b border-zinc-100 text-zinc-500 font-medium">
                    <th class="py-2 pl-2.5 pr-1.5 whitespace-nowrap">快照文件名</th>
                    <th class="py-2 px-1.5 whitespace-nowrap">大小</th>
                    <th class="py-2 px-1.5 whitespace-nowrap">时间</th>
                    <th class="py-2 pl-1.5 pr-2.5 text-right whitespace-nowrap">操作</th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-zinc-100 num-tabular">
                  <tr v-for="b in backups.slice(0, 15)" :key="b.name" class="hover:bg-zinc-50">
                    <td class="py-2 pl-2.5 pr-1.5 font-medium text-[#18181B] whitespace-nowrap truncate max-w-[195px]" :title="b.name">{{ b.name }}</td>
                    <td class="py-2 px-1.5 text-zinc-500 whitespace-nowrap">{{ formatKb(b.size) }}</td>
                    <td class="py-2 px-1.5 text-zinc-500 whitespace-nowrap">{{ b.ts }}</td>
                    <td class="py-2 pl-1.5 pr-2.5 text-right whitespace-nowrap space-x-2">
                      <a :href="`/api/backups/file?name=${encodeURIComponent(b.name)}`" class="text-[#2563EB] hover:underline">下载</a>
                      <button type="button" class="text-zinc-600 hover:text-[#18181B] hover:underline cursor-pointer" @click="previewImpact(b.name)">影响预览</button>
                      <button type="button" class="text-red-600 hover:underline cursor-pointer" @click="restoreBackup(b.name)">回滚恢复</button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </template>

      <!-- TAB 2: Ledger Sync & Excel Import -->
      <template v-else-if="activeTab === 'sync'">
        <div class="grid grid-cols-1 xl:grid-cols-12 gap-4">
          <section class="xl:col-span-5 bg-white rounded-2xl border border-zinc-200/80 p-5 space-y-4">
            <h2 class="text-[14.5px] font-semibold text-[#18181B]">内网台账同步配置</h2>
            <div class="p-3.5 rounded-xl bg-zinc-50 border border-zinc-100 text-[12px] space-y-1.5">
              <div><span class="text-zinc-500">当前源表：</span><span class="font-medium text-[#18181B]">{{ syncState?.ledger_name || '未检测到源台账' }}</span></div>
              <div><span class="text-zinc-500">源表修改：</span><span class="num-tabular text-[#18181B]">{{ syncState?.ledger_mtime || '—' }}</span></div>
              <div><span class="text-zinc-500">下次同步：</span><span class="num-tabular text-[#18181B]">{{ syncState?.next_run || '未开启定时' }}</span></div>
            </div>

            <div class="flex flex-wrap items-center gap-3">
              <label class="inline-flex items-center gap-2 text-[12.5px] cursor-pointer">
                <input v-model="syncCfg.enabled" type="checkbox" class="w-4 h-4 rounded" />
                启用每日定时同步
              </label>
              <input v-model="syncCfg.at" type="time" class="h-8.5 px-2.5 rounded-xl bg-zinc-50 border border-zinc-200 text-[12.5px] num-tabular" />
              <button type="button" class="h-8.5 px-3.5 rounded-full bg-zinc-100 hover:bg-zinc-200 text-[12px] font-medium cursor-pointer" @click="saveSyncConfig">保存设置</button>
            </div>

            <div class="flex flex-wrap items-center gap-2 pt-2 border-t border-zinc-100">
              <button type="button" :disabled="previewingSync" class="h-9 px-4 rounded-full bg-white border border-zinc-200 text-[12.5px] font-medium hover:bg-zinc-50 cursor-pointer" @click="previewImport">
                {{ previewingSync ? '比对中...' : '预览导入差异' }}
              </button>
              <button type="button" :disabled="runningSync" class="h-9 px-4 rounded-full bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-[12.5px] font-medium cursor-pointer" @click="runSyncNow">
                {{ runningSync ? '同步中...' : '立即同步入库' }}
              </button>
            </div>

            <div v-if="importPreview" class="p-3.5 rounded-xl bg-blue-50 border border-blue-200 text-[12px] text-blue-950 space-y-1 num-tabular">
              <div class="font-semibold">导入差异预览：</div>
              <div>新增 {{ importPreview.new ?? importPreview.to_insert ?? 0 }} 条 · 变更 {{ importPreview.changed ?? importPreview.to_update ?? 0 }} 条 · 未变 {{ importPreview.unchanged ?? 0 }} 条</div>
            </div>
          </section>

          <section class="xl:col-span-7 bg-white rounded-2xl border border-zinc-200/80 p-5 space-y-3">
            <h2 class="text-[14.5px] font-semibold text-[#18181B]">同步与回滚历史</h2>
            <div class="overflow-x-auto">
              <table v-col-resize="'cases_admin_sync'" class="w-full text-left border-collapse text-[12.5px]">
                <thead>
                  <tr class="bg-zinc-50 border-b border-zinc-100 text-zinc-500 font-medium">
                    <th class="py-2 pl-3 pr-2 whitespace-nowrap">时间</th>
                    <th class="py-2 px-2 whitespace-nowrap">方式</th>
                    <th class="py-2 px-2 whitespace-nowrap">结果摘要</th>
                    <th class="py-2 px-2 whitespace-nowrap">状态</th>
                    <th class="py-2 pl-2 pr-3 text-right whitespace-nowrap">操作</th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-zinc-100 num-tabular">
                  <tr v-for="r in syncState?.runs || []" :key="r.run_id || r.id" class="hover:bg-zinc-50">
                    <td class="py-2 pl-3 pr-2 text-zinc-700 whitespace-nowrap">{{ r.at || r.ts }}</td>
                    <td class="py-2 px-2 text-zinc-600 whitespace-nowrap">{{ r.trigger || 'manual' }}</td>
                    <td class="py-2 px-2 text-zinc-700 whitespace-nowrap">+{{ r.new || 0 }} / ~{{ r.changed || 0 }} / ={{ r.unchanged || 0 }}</td>
                    <td class="py-2 px-2 whitespace-nowrap">
                      <span class="px-2 py-0.5 rounded-full text-[11px]" :class="r.reverted ? 'bg-zinc-100 text-zinc-500' : r.status === 'ok' ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'">
                        {{ r.reverted ? '已撤销' : r.status }}
                      </span>
                    </td>
                    <td class="py-2 pl-2 pr-3 text-right">
                      <button v-if="r.status === 'ok' && r.safety && !r.reverted" type="button" class="text-red-600 hover:underline cursor-pointer" @click="undoSync(r.run_id)">
                        撤销同步
                      </button>
                      <span v-else class="text-zinc-300">—</span>
                    </td>
                  </tr>
                  <tr v-if="!(syncState?.runs || []).length"><td colspan="5" class="py-8 text-center text-zinc-400">暂无同步记录</td></tr>
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </template>

      <!-- TAB 3: Users & Permissions -->
      <template v-else-if="activeTab === 'users'">
        <div class="grid grid-cols-1 xl:grid-cols-12 gap-4">
          <section class="xl:col-span-4 bg-white rounded-2xl border border-zinc-200/80 p-5 space-y-4">
            <h2 class="text-[14.5px] font-semibold text-[#18181B]">新建成员</h2>
            <form class="space-y-2.5" @submit.prevent="createUser">
              <input v-model.trim="newUser.display_name" type="text" required placeholder="成员姓名（如：张律师）" class="w-full h-9 px-3 rounded-xl bg-zinc-50 border border-zinc-200 text-[12.5px]" />
              <input v-model.trim="newUser.username" type="text" placeholder="登录账号（留空默认同姓名）" class="w-full h-9 px-3 rounded-xl bg-zinc-50 border border-zinc-200 text-[12.5px]" />
              <div class="grid grid-cols-2 gap-2">
                <select v-model="newUser.role" class="h-9 px-2.5 rounded-xl bg-zinc-50 border border-zinc-200 text-[12.5px]">
                  <option value="editor">经办人</option>
                  <option value="viewer">只读成员</option>
                  <option value="admin">管理员</option>
                </select>
                <input v-model="newUser.password" type="password" placeholder="初始口令（可留空自动生成）" class="h-9 px-2.5 rounded-xl bg-zinc-50 border border-zinc-200 text-[12px]" />
              </div>
              <button type="submit" class="w-full h-9 rounded-full bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-[12.5px] font-medium cursor-pointer">创建账号</button>
            </form>

            <div class="pt-3 border-t border-zinc-100 space-y-2">
              <div class="text-[12.5px] font-semibold text-[#18181B]">批量建号（每行一个姓名）</div>
              <textarea v-model="batchNames" rows="3" placeholder="张三&#10;李四" class="w-full p-2.5 rounded-xl bg-zinc-50 border border-zinc-200 text-[12px]"></textarea>
              <button type="button" class="h-8.5 px-4 rounded-full bg-zinc-100 hover:bg-zinc-200 text-[12px] font-medium cursor-pointer" @click="createBatchUsers">批量生成经办账号</button>
            </div>

            <div v-if="pwdBanner" class="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-[12px] text-emerald-900 break-all">
              {{ pwdBanner }}
            </div>
          </section>

          <section class="xl:col-span-8 bg-white rounded-2xl border border-zinc-200/80 p-5 space-y-3">
            <div class="flex items-center justify-between">
              <h2 class="text-[14.5px] font-semibold text-[#18181B]">成员列表</h2>
              <span class="text-[12px] text-zinc-400 num-tabular">{{ users.length }} 人</span>
            </div>
            <div class="overflow-x-auto">
              <table v-col-resize="'cases_admin_users'" class="w-full text-left border-collapse text-[12.5px]">
                <thead>
                  <tr class="bg-zinc-50 border-b border-zinc-100 text-zinc-500 font-medium">
                    <th class="py-2 pl-3 pr-2 whitespace-nowrap">姓名 / 账号</th>
                    <th class="py-2 px-2 whitespace-nowrap">角色</th>
                    <th class="py-2 px-2 whitespace-nowrap">状态</th>
                    <th class="py-2 px-2 whitespace-nowrap">最近登录</th>
                    <th class="py-2 pl-2 pr-3 text-right whitespace-nowrap">操作</th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-zinc-100">
                  <tr v-for="u in users" :key="u.id" class="hover:bg-zinc-50">
                    <td class="py-2 pl-3 pr-2 whitespace-nowrap">
                      <div class="font-medium text-[#18181B]">{{ u.display_name }}</div>
                      <div class="text-[11px] text-zinc-400 num-tabular">{{ u.username }}</div>
                    </td>
                    <td class="py-2 px-2 whitespace-nowrap">
                      <select :value="u.role" class="h-7.5 px-2 rounded-lg bg-zinc-50 border border-zinc-200 text-[12px]" @change="updateUser(u, { role: $event.target.value })">
                        <option value="admin">管理员</option>
                        <option value="editor">经办人</option>
                        <option value="viewer">只读成员</option>
                      </select>
                    </td>
                    <td class="py-2 px-2 whitespace-nowrap">
                      <button type="button" class="px-2.5 py-0.5 rounded-full text-[11px] font-medium cursor-pointer" :class="u.active ? 'bg-emerald-50 text-emerald-700' : 'bg-zinc-100 text-zinc-500'" @click="updateUser(u, { active: !u.active })">
                        {{ u.active ? '启用' : '停用' }}
                      </button>
                    </td>
                    <td class="py-2 px-2 text-zinc-500 text-[11.5px] num-tabular whitespace-nowrap">{{ u.last_login_at || '从未' }}</td>
                    <td class="py-2 pl-2 pr-3 text-right whitespace-nowrap">
                      <button type="button" class="text-[12px] text-[#2563EB] hover:underline cursor-pointer" @click="resetUserPwd(u)">重置口令</button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </template>

      <!-- TAB 4: Audit Log & Hash Verify -->
      <template v-else-if="activeTab === 'audit'">
        <div class="bg-white rounded-2xl border border-zinc-200/80 p-5 space-y-4">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <div class="flex flex-wrap items-center gap-2">
              <input v-model.trim="auditFilter.actor" type="text" placeholder="按操作人筛选" class="h-8.5 px-3 rounded-xl bg-zinc-50 border border-zinc-200 text-[12px]" @keyup.enter="loadAudit" />
              <input v-model.trim="auditFilter.action" type="text" placeholder="动作（create/update...）" class="h-8.5 px-3 rounded-xl bg-zinc-50 border border-zinc-200 text-[12px]" @keyup.enter="loadAudit" />
              <button type="button" class="h-8.5 px-3.5 rounded-full bg-zinc-100 hover:bg-zinc-200 text-[12px] font-medium cursor-pointer" @click="loadAudit">查询</button>
            </div>
            <div class="flex items-center gap-2">
              <button type="button" class="h-8.5 px-3.5 rounded-full bg-white border border-zinc-200 hover:bg-zinc-50 text-[12px] font-medium text-zinc-700 inline-flex items-center gap-1.5 cursor-pointer" @click="printAuditLogs">
                <Printer class="w-3.5 h-3.5" :stroke-width="1.8" />
                <span>打印日志</span>
              </button>
              <button type="button" class="h-8.5 px-4 rounded-full bg-[#2563EB] text-white text-[12px] font-medium cursor-pointer" @click="verifyAuditChain">校验防篡改哈希链</button>
            </div>
          </div>

          <div v-if="auditChain" class="p-3 rounded-xl border text-[12px]" :class="auditChain.ok ? 'bg-emerald-50 border-emerald-200 text-emerald-900' : 'bg-red-50 border-red-200 text-red-900'">
            链校验结果：{{ auditChain.ok ? '完整无篡改' : '异常告警' }} · 已核验 {{ auditChain.checked ?? auditChain.total ?? 0 }} 条审计记录
          </div>

          <div class="overflow-x-auto">
            <table v-col-resize="'cases_admin_audit'" class="w-full text-left border-collapse text-[12.5px]">
              <thead>
                <tr class="bg-zinc-50 border-b border-zinc-100 text-zinc-500 font-medium">
                  <th class="py-2 pl-3 pr-2 whitespace-nowrap">时间</th>
                  <th class="py-2 px-2 whitespace-nowrap">操作人</th>
                  <th class="py-2 px-2 whitespace-nowrap">动作 / 对象</th>
                  <th class="py-2 px-2 whitespace-nowrap">摘要</th>
                  <th class="py-2 pl-2 pr-3 text-right whitespace-nowrap">IP</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-zinc-100">
                <tr v-for="a in auditRows" :key="a.id" class="hover:bg-zinc-50">
                  <td class="py-2 pl-3 pr-2 text-zinc-500 num-tabular whitespace-nowrap">{{ a.ts }}</td>
                  <td class="py-2 px-2 font-medium text-[#18181B] whitespace-nowrap">{{ a.actor_name }}</td>
                  <td class="py-2 px-2 text-zinc-600 whitespace-nowrap">{{ a.action }} / {{ a.entity }}</td>
                  <td class="py-2 px-2 text-zinc-700 max-w-[460px] truncate" :title="a.summary">{{ a.summary }}</td>
                  <td class="py-2 pl-2 pr-3 text-right text-zinc-400 num-tabular whitespace-nowrap">{{ a.ip || '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </template>

      <!-- TAB 5: Fields, Policy & Transfers -->
      <template v-else-if="activeTab === 'policy'">
        <div class="grid grid-cols-1 xl:grid-cols-12 gap-4">
          <section class="xl:col-span-6 bg-white rounded-2xl border border-zinc-200/80 p-5 space-y-4">
            <div class="flex items-center justify-between">
              <h2 class="text-[14.5px] font-semibold text-[#18181B]">字段词典维护</h2>
              <span class="text-[12px] text-zinc-400 num-tabular">{{ dictDomainsList.length }} 类字段</span>
            </div>

            <div class="flex flex-wrap gap-1.5">
              <button
                v-for="dom in dictDomainsList"
                :key="dom.key"
                type="button"
                class="px-3 py-1 rounded-full text-[12px] font-medium whitespace-nowrap transition cursor-pointer num-tabular"
                :class="dictDomain === dom.key ? 'bg-[#2563EB] text-white' : 'bg-zinc-100 text-zinc-600 hover:text-zinc-900'"
                @click="dictDomain = dom.key"
              >
                {{ dom.label }} ({{ dom.count }})
              </button>
            </div>

            <div class="flex items-center gap-2">
              <input v-model.trim="newDictVal" type="text" placeholder="新增词条值" class="flex-1 min-w-[140px] h-9 px-3 rounded-xl bg-zinc-50 border border-zinc-200 text-[12.5px]" @keyup.enter="addDictVal" />
              <button type="button" class="h-9 px-4 rounded-full bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-[12.5px] font-medium whitespace-nowrap cursor-pointer" @click="addDictVal">添加</button>
            </div>

            <div class="flex flex-wrap gap-1.5 max-h-[280px] overflow-y-auto pt-1">
              <span
                v-for="val in (dictData?.values?.[dictDomain] || [])"
                :key="val"
                class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[12px]"
                :class="(dictData?.custom?.[dictDomain] || []).includes(val) ? 'bg-blue-50 text-[#1D4ED8] border border-blue-200' : 'bg-zinc-100 text-zinc-700'"
              >
                <span>{{ val }}</span>
                <button
                  v-if="(dictData?.custom?.[dictDomain] || []).includes(val)"
                  type="button"
                  class="text-blue-400 hover:text-red-600 cursor-pointer"
                  @click="delDictVal(val)"
                >×</button>
              </span>
              <div v-if="!(dictData?.values?.[dictDomain] || []).length" class="w-full py-6 text-center text-[12px] text-zinc-400">该字段暂无词条</div>
            </div>
          </section>

          <section class="xl:col-span-6 bg-white rounded-2xl border border-zinc-200/80 p-5 space-y-4">
            <h2 class="text-[14.5px] font-semibold text-[#18181B]">承办人策略与移交审批</h2>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 text-[12px] pb-3 border-b border-zinc-100">
              <div>
                <label class="block text-zinc-500 mb-1">策略生效起始日</label>
                <input v-model="ownerPolicy.start_date" type="date" class="w-full h-9 px-3 rounded-xl bg-zinc-50 border border-zinc-200 text-[12.5px]" />
              </div>
              <div>
                <label class="block text-zinc-500 mb-1">认领期限(天)</label>
                <input v-model.number="ownerPolicy.claim_days" type="number" min="1" max="365" class="w-full h-9 px-3 rounded-xl bg-zinc-50 border border-zinc-200 text-[12.5px] num-tabular" />
              </div>
            </div>
            <div>
              <button type="button" class="h-9 px-4 rounded-full bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-[12.5px] font-medium whitespace-nowrap cursor-pointer" @click="saveOwnerPolicy">保存策略参数</button>
            </div>

            <div class="divide-y divide-zinc-100 max-h-[240px] overflow-y-auto pt-1">
              <div v-for="tr in transfers" :key="tr.id" class="py-2.5 flex items-center justify-between gap-2 text-[12px]">
                <div class="min-w-0">
                  <div class="font-medium text-[#18181B] truncate">#{{ tr.case_id }} · {{ tr.from_owner || '未指派' }} → {{ tr.to_owner }}</div>
                  <div class="text-zinc-500 truncate">{{ tr.reason || '承办人变更申请' }} · {{ tr.status }}</div>
                </div>
                <div v-if="tr.status === 'pending'" class="shrink-0 flex items-center gap-1.5">
                  <button type="button" class="px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 hover:bg-emerald-100 cursor-pointer" @click="reviewTransfer(tr.id, 'approve')">通过</button>
                  <button type="button" class="px-2.5 py-1 rounded-full bg-red-50 text-red-700 hover:bg-red-100 cursor-pointer" @click="reviewTransfer(tr.id, 'reject')">驳回</button>
                </div>
              </div>
              <div v-if="!transfers.length" class="py-6 text-center text-[12px] text-zinc-400">暂无承办人移交申请</div>
            </div>
          </section>
        </div>
      </template>
    </template>

    <div class="pt-2 text-center text-[11.5px] text-zinc-400">
      © 2026 示例科技有限公司 · 内部专有软件系统 · 严禁外传
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue';
import { DatabaseBackup, FileText, Loader2, Monitor, Package, Printer, ShieldAlert } from 'lucide-vue-next';
import { apiFetch, isAdmin, notify } from '../api/client';
import { askConfirm } from '../utils/confirm';
import { printTableA4 } from '../utils/printA4';

const adminRole = computed(() => isAdmin());
const tabs = [
  { key: 'diag', label: '诊断与备份' },
  { key: 'sync', label: '台账同步与导入' },
  { key: 'users', label: '成员与权限' },
  { key: 'audit', label: '审计日志' },
  { key: 'policy', label: '字段与参数' },
];
const activeTab = ref('diag');
const loading = ref(true);
const downloadingKey = ref('');

async function downloadSystemFile(key, url, fallbackName) {
  downloadingKey.value = key;
  try {
    const res = await fetch(url, { credentials: 'include' });
    if (!res.ok) {
      let msg = `下载失败 (${res.status})`;
      try {
        const j = await res.json();
        msg = j?.error || j?.detail || msg;
      } catch {
        // ignore
      }
      throw new Error(msg);
    }
    const cd = res.headers.get('Content-Disposition') || '';
    let fname = fallbackName;
    const mStar = cd.match(/filename\*=UTF-8''([^;]+)/i);
    const mPlain = cd.match(/filename="([^"]+)"/i);
    if (mStar && mStar[1]) fname = decodeURIComponent(mStar[1]);
    else if (mPlain && mPlain[1]) fname = mPlain[1];

    const blob = await res.blob();
    const objUrl = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = objUrl;
    a.download = fname;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(objUrl), 4000);
    notify(`已导出 ${fname}`, 'success');
  } catch (e) {
    notify(e.message || '导出失败', 'error');
  } finally {
    downloadingKey.value = '';
  }
}

// Tab 1
const diag = ref(null);
const backups = ref([]);
const backupTotalSize = ref(0);
const creatingBackup = ref(false);
const impactPreview = ref(null);

// Tab 2
const syncState = ref(null);
const syncCfg = reactive({ enabled: false, at: '03:00' });
const previewingSync = ref(false);
const runningSync = ref(false);
const importPreview = ref(null);

// Tab 3
const users = ref([]);
const newUser = reactive({ display_name: '', username: '', role: 'editor', password: '' });
const batchNames = ref('');
const pwdBanner = ref('');

// Tab 4
const auditRows = ref([]);
const auditFilter = reactive({ actor: '', action: '' });
const auditChain = ref(null);

// Tab 5
const dictData = ref(null);
const dictDomain = ref('cause');
const newDictVal = ref('');
const dictDomainsList = computed(() => {
  const doms = dictData.value?.domains || {};
  const vals = dictData.value?.values || {};
  if (Array.isArray(doms)) {
    return doms.map((k) => ({ key: k, label: k, count: (vals[k] || []).length }));
  }
  return Object.entries(doms).map(([key, label]) => ({
    key,
    label: label || key,
    count: (vals[key] || []).length,
  }));
});
const ownerPolicy = reactive({ start_date: '', claim_days: 30 });
const transfers = ref([]);

function formatKb(bytes) {
  const b = Number(bytes || 0);
  if (b >= 1024 * 1024) return `${(b / (1024 * 1024)).toFixed(2)} MB`;
  return `${Math.max(1, Math.round(b / 1024))} KB`;
}

async function loadTabData(key) {
  if (!adminRole.value) { loading.value = false; return; }
  loading.value = true;
  try {
    if (key === 'diag') {
      const [d, b] = await Promise.all([apiFetch('/api/diagnostics'), apiFetch('/api/backups')]);
      diag.value = d;
      backups.value = b?.rows || [];
      backupTotalSize.value = b?.total_size || 0;
    } else if (key === 'sync') {
      const st = await apiFetch('/api/ledger-sync');
      syncState.value = st;
      syncCfg.enabled = Boolean(st?.config?.enabled);
      syncCfg.at = st?.config?.at || '03:00';
    } else if (key === 'users') {
      const u = await apiFetch('/api/users');
      users.value = u?.rows || [];
    } else if (key === 'audit') {
      await loadAudit();
    } else if (key === 'policy') {
      const [dc, pol, tr] = await Promise.all([
        apiFetch('/api/dict'),
        apiFetch('/api/owner-policy'),
        apiFetch('/api/owner-transfers', { params: { status: 'all' } }),
      ]);
      dictData.value = dc;
      const domKeys = Array.isArray(dc?.domains) ? dc.domains : Object.keys(dc?.domains || {});
      if (domKeys.length && !domKeys.includes(dictDomain.value)) dictDomain.value = domKeys[0];
      ownerPolicy.start_date = pol?.policy?.start_date || '';
      ownerPolicy.claim_days = pol?.policy?.claim_days || 30;
      transfers.value = tr?.rows || [];
    }
  } catch (err) {
    notify(err.message || '加载失败', 'error');
  } finally {
    loading.value = false;
  }
}

function switchTab(k) {
  activeTab.value = k;
  loadTabData(k);
}

async function createBackup() {
  creatingBackup.value = true;
  try {
    const res = await apiFetch('/api/backups', { method: 'POST' });
    backups.value = res?.rows || backups.value;
    notify(`已生成快照 ${res?.name || ''}`, 'success');
  } catch (e) { notify(e.message, 'error'); }
  finally { creatingBackup.value = false; }
}

async function previewImpact(name) {
  try { impactPreview.value = await apiFetch('/api/backups/impact', { params: { name } }); }
  catch (e) { notify(e.message, 'error'); }
}

async function restoreBackup(name) {
  const ok = await askConfirm({
    title: '高危操作：回滚数据库快照',
    message: `即将将全库回滚至快照「${name}」，回滚后该快照之后新增或修改的记录将被覆盖（系统会自动留存回滚前安全备份）。`,
    confirmText: '确认回滚',
    danger: true,
    requireWord: '回滚',
  });
  if (!ok) return;
  try {
    await apiFetch('/api/backups/restore', { method: 'POST', body: { name } });
    notify('已回滚恢复，建议刷新页面', 'success');
    await loadTabData('diag');
  } catch (e) { notify(e.message, 'error'); }
}

async function saveSyncConfig() {
  try {
    await apiFetch('/api/ledger-sync/config', { method: 'PUT', body: { enabled: syncCfg.enabled, at: syncCfg.at } });
    notify('定时同步配置已保存', 'success');
    await loadTabData('sync');
  } catch (e) { notify(e.message, 'error'); }
}

async function previewImport() {
  previewingSync.value = true;
  try { importPreview.value = await apiFetch('/api/import/preview'); }
  catch (e) { notify(e.message, 'error'); }
  finally { previewingSync.value = false; }
}

async function runSyncNow() {
  const ok = await askConfirm({
    title: '立即同步内网源台账',
    message: '系统将按源台账覆盖/新增匹配数据，并在同步前自动生成安全快照（支持随时撤销）。',
    confirmText: '开始同步',
  });
  if (!ok) return;
  runningSync.value = true;
  try {
    await apiFetch('/api/ledger-sync/run', { method: 'POST' });
    notify('台账同步完成', 'success');
    await loadTabData('sync');
  } catch (e) { notify(e.message, 'error'); }
  finally { runningSync.value = false; }
}

async function undoSync(runId) {
  const ok = await askConfirm({
    title: '撤销该次台账同步',
    message: '确认撤销本次同步批次并恢复至同步前数据库状态？',
    confirmText: '确认撤销',
    danger: true,
  });
  if (!ok) return;
  try {
    await apiFetch('/api/ledger-sync/undo', { method: 'POST', body: { run_id: runId } });
    notify('已撤销该次同步', 'success');
    await loadTabData('sync');
  } catch (e) { notify(e.message, 'error'); }
}

async function createUser() {
  pwdBanner.value = '';
  try {
    const res = await apiFetch('/api/users', { method: 'POST', body: { ...newUser } });
    if (res?.generated_password || res?.password) {
      pwdBanner.value = `新账号 ${newUser.display_name} 初始口令：${res.generated_password || res.password}`;
    }
    newUser.display_name = ''; newUser.username = ''; newUser.password = '';
    notify('已创建成员账号', 'success');
    await loadTabData('users');
  } catch (e) { notify(e.message, 'error'); }
}

async function createBatchUsers() {
  const names = batchNames.value.split(/[\r\n,，]+/).map((s) => s.trim()).filter(Boolean);
  if (!names.length) return;
  try {
    const res = await apiFetch('/api/users/batch', { method: 'POST', body: { names, role: 'editor' } });
    batchNames.value = '';
    pwdBanner.value = `批量建号完成：新增 ${res?.created?.length || 0} 人`;
    notify('批量建号完成', 'success');
    await loadTabData('users');
  } catch (e) { notify(e.message, 'error'); }
}

async function updateUser(u, patch) {
  if (patch.active === false) {
    const ok = await askConfirm({
      title: '停用成员账号',
      message: `停用后「${u.display_name}」将立即失去登录权限，是否继续？`,
      confirmText: '确认停用',
      danger: true,
    });
    if (!ok) return;
  } else if (patch.role === 'admin' && u.role !== 'admin') {
    const ok = await askConfirm({
      title: '授予管理员权限',
      message: `确认将「${u.display_name}」设为管理员？其将拥有备份回滚与成员权限管理能力。`,
      confirmText: '确认授权',
    });
    if (!ok) { await loadTabData('users'); return; }
  }
  try {
    await apiFetch(`/api/users/${u.id}`, { method: 'PUT', body: patch });
    notify('成员信息已更新', 'success');
    await loadTabData('users');
  } catch (e) { notify(e.message, 'error'); }
}

async function resetUserPwd(u) {
  const ok = await askConfirm({
    title: '重置成员登录口令',
    message: `确认重置「${u.display_name}」的登录口令？原口令将立即失效。`,
    confirmText: '确认重置',
    danger: true,
  });
  if (!ok) return;
  try {
    const res = await apiFetch(`/api/users/${u.id}/reset-password`, { method: 'POST', body: {} });
    pwdBanner.value = `「${u.display_name}」新口令：${res?.password || res?.generated_password || '已重置'}`;
    notify('口令已重置', 'success');
  } catch (e) { notify(e.message, 'error'); }
}

async function loadAudit() {
  const res = await apiFetch('/api/audit', { params: { actor: auditFilter.actor, action: auditFilter.action, size: 60 } });
  auditRows.value = res?.rows || [];
}

function printAuditLogs() {
  printTableA4({
    title: '诉讼案件系统操作审计日志',
    subtitle: `共 ${auditRows.value.length} 条记录`,
    headers: ['时间', '操作人', '动作 / 对象', '操作摘要', '来源 IP'],
    rows: auditRows.value.map((a) => [a.ts, a.actor_name, `${a.action} / ${a.entity}`, a.summary, a.ip || '—']),
    landscape: true,
  });
}

async function verifyAuditChain() {
  try { auditChain.value = await apiFetch('/api/audit/verify'); }
  catch (e) { notify(e.message, 'error'); }
}

async function addDictVal() {
  if (!newDictVal.value) return;
  try {
    await apiFetch(`/api/dict/${encodeURIComponent(dictDomain.value)}`, { method: 'POST', body: { value: newDictVal.value } });
    newDictVal.value = '';
    dictData.value = await apiFetch('/api/dict');
    notify('已添加字典词条', 'success');
  } catch (e) { notify(e.message, 'error'); }
}

async function delDictVal(val) {
  const ok = await askConfirm({
    title: '删除自定义词条',
    message: `确认删除词条「${val}」？`,
    confirmText: '删除',
    danger: true,
  });
  if (!ok) return;
  try {
    await apiFetch(`/api/dict/${encodeURIComponent(dictDomain.value)}/${encodeURIComponent(val)}`, { method: 'DELETE' });
    dictData.value = await apiFetch('/api/dict');
    notify('已删除词条', 'success');
  } catch (e) { notify(e.message, 'error'); }
}

async function saveOwnerPolicy() {
  try {
    await apiFetch('/api/system/owner-policy', { method: 'PUT', body: { ...ownerPolicy } });
    notify('承办人策略已更新', 'success');
  } catch (e) { notify(e.message, 'error'); }
}

async function reviewTransfer(id, action) {
  try {
    await apiFetch(`/api/owner-transfers/${id}/review`, { method: 'POST', body: { action } });
    notify(action === 'approve' ? '已同意移交' : '已驳回移交', 'success');
    await loadTabData('policy');
  } catch (e) { notify(e.message, 'error'); }
}

onMounted(() => loadTabData('diag'));
</script>
