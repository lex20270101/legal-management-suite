<template>
  <Transition name="drawer-backdrop">
    <div
      v-if="assetId"
      class="fixed inset-0 z-40 bg-black/20 backdrop-blur-[4px] flex justify-end p-3"
      @click.self="$emit('close')"
    >
      <Transition name="drawer-slide" appear>
        <aside class="w-full max-w-[660px] h-full bg-white border border-[#E5E7EB] rounded-[20px] shadow-[0_24px_70px_-20px_rgba(17,17,17,0.22)] flex flex-col overflow-hidden">
          <!-- Dossier Header (Two-Row Hierarchy) -->
          <div class="px-6 pt-4 pb-3.5 border-b border-zinc-200/70 shrink-0 space-y-3">
            <div class="flex items-center justify-between gap-3">
              <div class="flex flex-wrap items-center gap-1.5 min-w-0">
                <template v-if="detail?.asset">
                  <span class="text-[11px] font-medium px-2.5 py-0.5 rounded-full border" :class="statusPillClass(detail.asset.status)">
                    {{ detail.asset.status || '未标注' }}
                  </span>
                  <span class="text-[11px] font-medium px-2 py-0.5 rounded-full bg-zinc-100 text-[#424245]">
                    {{ assetTypeLabel(detail.asset.type) }}
                  </span>
                  <span v-if="detail.asset.tm_class" class="text-[11px] font-medium px-2 py-0.5 rounded-full bg-zinc-100 text-[#6E6E73] num-tabular">
                    第 {{ detail.asset.tm_class }} 类 {{ detail.asset.tm_class_label || '' }}
                  </span>
                  <span v-if="detail.asset.nonuse_risk" class="text-[11px] font-medium px-2 py-0.5 rounded-full bg-[#FEF3F2] text-[#B42318] border border-[#FECDCA]">
                    撤三风险
                  </span>
                </template>
                <span v-else class="text-[12px] text-[#6E6E73]">资产档案</span>
              </div>

              <div class="flex items-center gap-1.5 shrink-0">
                <button
                  v-if="detail?.asset"
                  type="button"
                  class="h-8 px-3 rounded-full bg-[#F5F5F7] hover:bg-[#ECEEF2] text-[12px] font-medium text-[#111111] inline-flex items-center gap-1.5 press-detent cursor-pointer"
                  @click="printAssetDossierA4(detail)"
                >
                  <Printer class="w-3.5 h-3.5" :stroke-width="1.75" />
                  <span>打印</span>
                </button>
                <template v-if="editable && detail?.asset">
                  <button
                    type="button"
                    class="h-8 px-3 rounded-full bg-[#F5F5F7] hover:bg-[#ECEEF2] text-[12px] font-medium text-[#111111] inline-flex items-center gap-1.5 press-detent cursor-pointer"
                    @click="$emit('edit', detail.asset)"
                  >
                    <Pencil class="w-3.5 h-3.5" :stroke-width="1.75" />
                    <span>编辑</span>
                  </button>
                  <button
                    type="button"
                    :disabled="deleting"
                    class="h-8 px-3 rounded-full bg-[#FEF3F2] hover:bg-[#FEE4E2] text-[12px] font-medium text-[#B42318] inline-flex items-center gap-1.5 press-detent cursor-pointer"
                    @click="handleDeleteAsset"
                  >
                    <Trash2 class="w-3.5 h-3.5" :stroke-width="1.75" />
                    <span>{{ deleting ? '删除中' : '删除' }}</span>
                  </button>
                </template>
                <button
                  type="button"
                  class="w-8 h-8 rounded-full hover:bg-[#F5F5F7] flex items-center justify-center text-[#6E6E73] hover:text-[#111111] transition cursor-pointer press-detent"
                  @click="$emit('close')"
                >
                  <X class="w-4 h-4" :stroke-width="1.75" />
                </button>
              </div>
            </div>

            <div class="flex items-center gap-3.5 min-w-0">
              <div v-if="detail?.asset" class="relative group w-14 h-14 rounded-xl bg-[#F9FAFB] border border-[#E5E7EB] flex items-center justify-center overflow-hidden shrink-0">
                <img v-if="detail.asset.image_url" :src="detail.asset.image_url" :alt="detail.asset.name" class="w-full h-full object-contain p-1" />
                <Stamp v-else class="w-6 h-6 text-[#C7C7CC]" :stroke-width="1.75" />
                <label
                  v-if="editable"
                  title="点击更换图样"
                  class="absolute inset-0 bg-black/50 opacity-0 group-hover:opacity-100 transition flex items-center justify-center text-white text-[10px] cursor-pointer"
                >
                  <Upload class="w-3.5 h-3.5" :stroke-width="1.75" />
                  <input type="file" accept="image/*" class="hidden" @change="handleImageUpload" />
                </label>
              </div>
              <div class="min-w-0 flex-1">
                <h2 class="text-[18px] font-semibold tracking-[-0.02em] text-[#18181B] leading-snug truncate">
                  {{ detail?.asset?.name || '资产详情' }}
                </h2>
                <div v-if="detail?.asset" class="mt-0.5 text-[13px] text-[#424245] num-tabular truncate">
                  {{ detail.asset.reg_no || '无注册号' }} · {{ detail.asset.owner || detail.asset.applicant || '未标注主体' }}
                </div>
              </div>
            </div>
          </div>

          <!-- Underline Tabs -->
          <div v-if="detail?.asset" class="px-6 border-b border-zinc-200/80 flex items-center gap-5 overflow-x-auto shrink-0">
            <button
              v-for="tab in drawerTabs"
              :key="tab.key"
              type="button"
              class="border-b-2 -mb-px pb-2.5 pt-2.5 text-[13px] font-medium whitespace-nowrap transition cursor-pointer num-tabular"
              :class="activeTab === tab.key ? 'text-[#4F46E5] border-[#4F46E5]' : 'text-[#6E6E73] border-transparent hover:text-[#18181B]'"
              @click="activeTab = tab.key"
            >
              {{ tab.label }}
              <span v-if="tab.count !== undefined" class="ml-1 text-[11px] opacity-75">{{ tab.count }}</span>
            </button>
          </div>

          <!-- Body -->
          <div class="flex-1 overflow-y-auto px-6 py-5 space-y-5">
            <div v-if="loading" class="py-16 flex flex-col items-center justify-center gap-2.5 text-[#6E6E73]">
              <Loader2 class="w-5 h-5 animate-spin text-[#4F46E5]" :stroke-width="1.75" />
              <span class="text-[13px]">正在加载资产档案...</span>
            </div>

            <div v-else-if="errorMsg" class="p-4 rounded-2xl bg-[#FEF3F2] border border-[#FECDCA] text-[13px] text-[#B42318]">
              {{ errorMsg }}
            </div>

            <template v-else-if="detail?.asset">
              <!-- Tab 1: 基础档案 (Dossier Layout: 3-Cell Summary Strip + 2-Col Ruled List + Left-Border Quote) -->
              <template v-if="activeTab === 'basic'">
                <div class="grid grid-cols-3 divide-x divide-zinc-200/70 rounded-xl bg-[#F8F9FA] border border-zinc-200/80">
                  <div class="px-4 py-3 num-tabular">
                    <div class="text-[11px] text-[#6E6E73]">注册 / 申请号</div>
                    <div class="text-[14px] font-semibold text-[#18181B] mt-0.5 truncate">{{ detail.asset.reg_no || '—' }}</div>
                  </div>
                  <div class="px-4 py-3 num-tabular">
                    <div class="text-[11px] text-[#6E6E73]">专用权到期日</div>
                    <div class="text-[14px] font-semibold text-[#18181B] mt-0.5 truncate">{{ formatDate(detail.asset.expire_date) }}</div>
                  </div>
                  <div class="px-4 py-3 num-tabular">
                    <div class="text-[11px] text-[#6E6E73]">类别 / 法域</div>
                    <div class="text-[14px] font-semibold text-[#18181B] mt-0.5 truncate">{{ assetTypeLabel(detail.asset.type) }} · {{ detail.asset.region || '中国大陆' }}</div>
                  </div>
                </div>

                <div v-if="assetDetailAudit.anomalies.length || assetDetailAudit.missing.length" class="p-3.5 rounded-xl bg-[#FFFAEB] border border-[#FEDF89] text-[12px] text-[#92400E] space-y-1">
                  <div v-for="(item, idx) in assetDetailAudit.anomalies" :key="idx" class="font-medium text-[#B45309]">· {{ item.msg }}</div>
                  <div v-if="assetDetailAudit.missing.length">
                    <span class="font-semibold text-[#B45309]">漏填项：</span>{{ assetDetailAudit.missing.join('、') }}
                  </div>
                </div>

                <div>
                  <div class="text-[12px] font-semibold text-[#6E6E73] mb-1">核心档案与期限节点</div>
                  <div class="grid grid-cols-1 sm:grid-cols-2 gap-x-8">
                    <div v-for="field in metaFields" :key="field.label" class="py-2.5 border-b border-zinc-100 flex items-baseline justify-between gap-4">
                      <span class="text-[12px] text-[#6E6E73] shrink-0">{{ field.label }}</span>
                      <span class="text-[13px] font-medium text-[#18181B] text-right num-tabular break-all">{{ field.value }}</span>
                    </div>
                  </div>
                </div>

                <div v-if="detail.asset.goods || detail.asset.goods_services || detail.asset.latest || detail.asset.remark" class="space-y-4 pt-1">
                  <div v-if="detail.asset.goods || detail.asset.goods_services" class="space-y-1.5">
                    <div class="text-[12px] font-semibold text-[#6E6E73]">核准商品 / 服务项</div>
                    <div class="pl-3.5 border-l-2 border-zinc-200 text-[13px] text-[#27272A] leading-[1.7] whitespace-pre-wrap">
                      {{ detail.asset.goods || detail.asset.goods_services }}
                    </div>
                  </div>
                  <div v-if="detail.asset.latest || detail.asset.remark" class="space-y-1.5">
                    <div class="text-[12px] font-semibold text-[#6E6E73]">最新动态与备注</div>
                    <div class="pl-3.5 border-l-2 border-zinc-200 text-[13px] text-[#27272A] leading-[1.7] whitespace-pre-wrap">
                      {{ [detail.asset.latest, detail.asset.remark].filter(Boolean).join('\n') }}
                    </div>
                  </div>
                </div>
              </template>

              <!-- Tab 2: 程序、许可、海关与费用 -->
              <template v-else-if="activeTab === 'legal'">
                <div class="space-y-4">
                  <div>
                    <div class="text-[12px] font-semibold text-[#6E6E73] mb-2">官方程序（{{ detail.procedures?.length || 0 }}）</div>
                    <div v-if="!detail.procedures?.length" class="p-3.5 rounded-[10px] bg-[#F9FAFB] text-[13px] text-[#6E6E73]">暂无关联程序案件</div>
                    <div v-else class="space-y-2">
                      <div v-for="p in detail.procedures" :key="p.id" class="p-3.5 rounded-[10px] bg-[#F9FAFB] border border-[#EFEFF4] flex items-center justify-between gap-3">
                        <div class="min-w-0">
                          <div class="text-[13px] font-medium text-[#111111] truncate">{{ p.kind }} · {{ p.target_name || p.counterparty || '相关程序' }}</div>
                          <div class="text-[12px] text-[#6E6E73] num-tabular mt-0.5">{{ p.direction || '—' }} · 提交 {{ formatDate(p.filed_date) }} · 期限 {{ formatDate(p.deadline) }}</div>
                        </div>
                        <span class="px-2.5 py-0.5 rounded-full text-[11px] font-medium border shrink-0" :class="statusPillClass(p.status)">{{ p.status || '进行中' }}</span>
                      </div>
                    </div>
                  </div>

                  <div>
                    <div class="text-[12px] font-semibold text-[#6E6E73] mb-2">许可备案（{{ detail.licenses?.length || 0 }}）</div>
                    <div v-if="!detail.licenses?.length" class="p-3.5 rounded-[10px] bg-[#F9FAFB] text-[13px] text-[#6E6E73]">暂无许可记录</div>
                    <div v-else class="space-y-2">
                      <div v-for="l in detail.licenses" :key="l.id" class="p-3.5 rounded-[10px] bg-[#F9FAFB] border border-[#EFEFF4] flex items-center justify-between gap-3">
                        <div class="min-w-0">
                          <div class="text-[13px] font-medium text-[#111111] truncate">{{ l.licensor || '—' }} → {{ l.licensee }}</div>
                          <div class="text-[12px] text-[#6E6E73] num-tabular mt-0.5">{{ l.license_type || '普通' }} · {{ formatDate(l.start_date) }} ~ {{ formatDate(l.end_date) }}</div>
                        </div>
                        <span class="px-2.5 py-0.5 rounded-full text-[11px] font-medium border shrink-0" :class="statusPillClass(l.recorded)">{{ l.recorded || '未备案' }}</span>
                      </div>
                    </div>
                  </div>

                  <div>
                    <div class="text-[12px] font-semibold text-[#6E6E73] mb-2">权属变动与海关备案（{{ (detail.transfers?.length || 0) + (detail.customs?.length || 0) }}）</div>
                    <div v-if="!detail.transfers?.length && !detail.customs?.length" class="p-3.5 rounded-[10px] bg-[#F9FAFB] text-[13px] text-[#6E6E73]">暂无变动或海关备案记录</div>
                    <div v-else class="space-y-2">
                      <div v-for="t in detail.transfers" :key="`t-${t.id}`" class="p-3.5 rounded-[10px] bg-[#F9FAFB] border border-[#EFEFF4] flex items-center justify-between gap-3">
                        <div class="min-w-0">
                          <div class="text-[13px] font-medium text-[#111111] truncate">{{ t.kind }}：{{ t.from_party || '—' }} → {{ t.to_party || '—' }}</div>
                          <div class="text-[12px] text-[#6E6E73] num-tabular mt-0.5">申请 {{ formatDate(t.apply_date) }} · 核准 {{ formatDate(t.approve_date) }}</div>
                        </div>
                        <span class="px-2.5 py-0.5 rounded-full text-[11px] font-medium border shrink-0" :class="statusPillClass(t.status)">{{ t.status || '办理中' }}</span>
                      </div>
                      <div v-for="c in detail.customs" :key="`c-${c.id}`" class="p-3.5 rounded-[10px] bg-[#F9FAFB] border border-[#EFEFF4] flex items-center justify-between gap-3">
                        <div class="min-w-0">
                          <div class="text-[13px] font-medium text-[#111111] truncate">海关知识产权备案 · {{ c.record_no || '无号' }}</div>
                          <div class="text-[12px] text-[#6E6E73] num-tabular mt-0.5">{{ formatDate(c.start_date) }} ~ {{ formatDate(c.end_date) }}</div>
                        </div>
                        <span class="px-2.5 py-0.5 rounded-full text-[11px] font-medium border shrink-0" :class="statusPillClass(c.status)">{{ c.status || '有效' }}</span>
                      </div>
                    </div>
                  </div>

                  <div v-if="detail.fees?.length">
                    <div class="text-[12px] font-semibold text-[#6E6E73] mb-2">关联费用明细（{{ detail.fees.length }}）</div>
                    <div class="space-y-2">
                      <div v-for="f in detail.fees" :key="f.id" class="p-3 rounded-[10px] bg-[#F9FAFB] border border-[#EFEFF4] flex items-center justify-between text-[13px] num-tabular">
                        <span>{{ f.category || '费用' }} · {{ formatDate(f.pay_date) }} · {{ f.agency || f.payer || '—' }}</span>
                        <strong class="text-[#111111]">¥{{ Number(f.amount || 0).toLocaleString('zh-CN') }}</strong>
                      </div>
                    </div>
                  </div>
                </div>
              </template>

              <!-- Tab 3: 撤三证据 -->
              <template v-else-if="activeTab === 'evidences'">
                <form v-if="editable" class="p-4 rounded-2xl bg-[#F9FAFB] border border-[#EFEFF4] space-y-3" @submit.prevent="handleAddEvidence">
                  <div class="text-[12px] font-semibold text-[#111111]">归档新使用证据</div>
                  <div class="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                    <select v-model="evForm.ev_type" class="h-9 px-2.5 rounded-[10px] bg-white border border-[#E5E7EB] text-[13px]">
                      <option value="销售合同">销售合同</option>
                      <option value="发票">发票</option>
                      <option value="广告宣传">广告宣传</option>
                      <option value="门店照片">门店照片</option>
                      <option value="电商页面">电商页面</option>
                      <option value="其他">其他</option>
                    </select>
                    <input v-model="evForm.period_start" type="date" class="h-9 px-2.5 rounded-[10px] bg-white border border-[#E5E7EB] text-[13px] num-tabular" />
                    <input v-model="evForm.period_end" type="date" class="h-9 px-2.5 rounded-[10px] bg-white border border-[#E5E7EB] text-[13px] num-tabular" />
                  </div>
                  <div class="flex flex-wrap items-center gap-2.5">
                    <input v-model.trim="evForm.description" type="text" placeholder="证据说明（如：2025年门店门头与包装使用照片）" class="flex-1 min-w-[200px] h-9 px-3 rounded-[10px] bg-white border border-[#E5E7EB] text-[13px]" />
                    <label class="h-9 px-3 rounded-[10px] bg-white border border-[#E5E7EB] text-[12px] text-[#374151] inline-flex items-center gap-1.5 cursor-pointer hover:border-[#4F46E5]">
                      <Paperclip class="w-3.5 h-3.5" :stroke-width="1.75" />
                      <span class="max-w-[120px] truncate">{{ evFileName || '附带文件' }}</span>
                      <input ref="evFileInput" type="file" class="hidden" @change="onEvFileChange" />
                    </label>
                    <button type="submit" :disabled="evSaving" class="h-9 px-4 rounded-full bg-[#4F46E5] text-white text-[12px] font-medium press-detent cursor-pointer">
                      {{ evSaving ? '上传中...' : '归档' }}
                    </button>
                  </div>
                </form>

                <div v-if="!detail.evidences?.length" class="py-10 text-center text-[13px] text-[#6E6E73]">暂无使用证据归档</div>
                <div v-else class="space-y-2.5">
                  <div v-for="ev in detail.evidences" :key="ev.id" class="p-3.5 rounded-2xl bg-[#F9FAFB] border border-[#EFEFF4] flex items-center justify-between gap-3">
                    <div class="min-w-0">
                      <div class="flex items-center gap-2">
                        <span class="px-2 py-0.5 rounded-full bg-white border border-[#E5E7EB] text-[11px] font-medium text-[#111111]">{{ ev.ev_type }}</span>
                        <span class="text-[13px] font-medium text-[#111111] truncate">{{ ev.description || ev.file_name || '使用证据' }}</span>
                      </div>
                      <div class="text-[12px] text-[#6E6E73] num-tabular mt-1">
                        证据期间：{{ formatDate(ev.period_start) }} ~ {{ formatDate(ev.period_end) }} · {{ ev.created_by || '' }}
                      </div>
                    </div>
                    <div class="flex items-center gap-1.5 shrink-0">
                      <a v-if="ev.file_url" :href="ev.file_url" target="_blank" class="h-8 px-3 rounded-full bg-white border border-[#E5E7EB] text-[12px] text-[#111111] inline-flex items-center gap-1 hover:border-[#4F46E5]">
                        <Download class="w-3.5 h-3.5" :stroke-width="1.75" />
                        <span>下载</span>
                      </a>
                      <button v-if="editable" type="button" class="w-8 h-8 rounded-full hover:bg-[#FEF3F2] text-[#6E6E73] hover:text-[#B42318] flex items-center justify-center cursor-pointer" @click="handleDeleteEvidence(ev.id)">
                        <Trash2 class="w-3.5 h-3.5" :stroke-width="1.75" />
                      </button>
                    </div>
                  </div>
                </div>
              </template>

              <!-- Tab 4: 备注纪要 -->
              <template v-else-if="activeTab === 'notes'">
                <form v-if="editable" class="flex items-center gap-2" @submit.prevent="handleAddNote">
                  <input v-model.trim="noteText" type="text" placeholder="添加新的跟进纪要或办理备注..." class="flex-1 h-10 px-3.5 rounded-full bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] focus:outline-none focus:bg-white focus:border-[#4F46E5]" />
                  <button type="submit" :disabled="!noteText || noteSaving" class="h-10 px-4 rounded-full bg-[#4F46E5] text-white text-[13px] font-medium disabled:opacity-50 press-detent cursor-pointer">
                    {{ noteSaving ? '提交中' : '记录' }}
                  </button>
                </form>

                <div v-if="!detail.notes?.length" class="py-10 text-center text-[13px] text-[#6E6E73]">暂无跟进纪要</div>
                <div v-else class="space-y-2.5">
                  <div v-for="n in detail.notes" :key="n.id" class="p-3.5 rounded-2xl bg-[#F9FAFB] border border-[#EFEFF4] flex items-start justify-between gap-3">
                    <div class="min-w-0">
                      <div class="text-[13px] text-[#111111] whitespace-pre-wrap">{{ n.content }}</div>
                      <div class="text-[12px] text-[#6E6E73] mt-1 num-tabular">{{ n.author }} · {{ n.ts }}</div>
                    </div>
                    <button v-if="editable" type="button" class="w-7 h-7 rounded-full hover:bg-[#FEF3F2] text-[#6E6E73] hover:text-[#B42318] flex items-center justify-center shrink-0 cursor-pointer" @click="handleDeleteNote(n.id)">
                      <Trash2 class="w-3.5 h-3.5" :stroke-width="1.75" />
                    </button>
                  </div>
                </div>
              </template>

              <!-- Tab 5: 审计日志 (含字段 diff) -->
              <template v-else-if="activeTab === 'history'">
                <div v-if="!detail.history?.length" class="py-10 text-center text-[13px] text-[#6E6E73]">暂无操作留痕记录</div>
                <div v-else class="space-y-2">
                  <div v-for="h in detail.history" :key="h.id" class="p-3.5 rounded-[10px] bg-[#F9FAFB] border border-[#EFEFF4] space-y-1.5">
                    <div class="text-[13px] font-medium text-[#111111]">{{ h.summary }}</div>
                    <div v-if="h.diff && typeof h.diff === 'object'" class="text-[12px] text-[#6E6E73] space-y-0.5 num-tabular">
                      <div v-for="(chg, fld) in h.diff" :key="fld">
                        <template v-if="chg && typeof chg === 'object' && ('from' in chg || 'to' in chg)">
                          {{ fld }}：{{ chg.from || '空' }} → {{ chg.to || '空' }}
                        </template>
                      </div>
                    </div>
                    <div class="text-[12px] text-[#6E6E73] num-tabular">{{ h.actor_name }} · {{ h.ts }}</div>
                  </div>
                </div>
              </template>
            </template>
          </div>
        </aside>
      </Transition>
    </div>
  </Transition>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue';
import { Download, Loader2, Paperclip, Pencil, Printer, Stamp, Trash2, Upload, X } from 'lucide-vue-next';
import { apiFetch, apiUpload, assetTypeLabel, canEdit, formatDate, notify, statusPillClass } from '../api/client';
import { printAssetDossierA4 } from '../utils/printA4';
import { auditAssetRecord } from '../utils/assetValidation';
import { askConfirm } from '../utils/confirm';

const props = defineProps({ assetId: [Number, String, null] });
const emit = defineEmits(['close', 'edit', 'changed']);

const loading = ref(false);
const deleting = ref(false);
const errorMsg = ref('');
const detail = ref(null);
const activeTab = ref('basic');

const noteText = ref('');
const noteSaving = ref(false);
const evSaving = ref(false);
const evFileInput = ref(null);
const evFileName = ref('');
const evForm = reactive({ ev_type: '销售合同', period_start: '', period_end: '', description: '' });

const editable = computed(() => canEdit());
const assetDetailAudit = computed(() => (detail.value?.asset ? auditAssetRecord(detail.value.asset) : { missing: [], anomalies: [] }));

const drawerTabs = computed(() => {
  const d = detail.value;
  if (!d) return [];
  const legalCount = (d.procedures?.length || 0) + (d.licenses?.length || 0) + (d.transfers?.length || 0) + (d.customs?.length || 0) + (d.fees?.length || 0);
  return [
    { key: 'basic', label: '基础档案' },
    { key: 'legal', label: '程序/许可/费用', count: legalCount },
    { key: 'evidences', label: '撤三证据', count: d.evidences?.length || 0 },
    { key: 'notes', label: '备注纪要', count: d.notes?.length || 0 },
    { key: 'history', label: '审计日志', count: d.history?.length || 0 },
  ];
});

async function loadDetail(id) {
  if (!id) {
    detail.value = null;
    return;
  }
  loading.value = true;
  errorMsg.value = '';
  try {
    detail.value = await apiFetch(`/api/assets/${id}`);
  } catch (err) {
    errorMsg.value = err.message || '加载详情失败';
  } finally {
    loading.value = false;
  }
}

watch(() => props.assetId, (id) => {
  activeTab.value = 'basic';
  loadDetail(id);
}, { immediate: true });

defineExpose({ reload: () => loadDetail(props.assetId) });

const metaFields = computed(() => {
  const a = detail.value?.asset;
  if (!a) return [];
  const base = [
    { label: '申请日期', value: formatDate(a.apply_date) },
    { label: '注册 / 授权日', value: formatDate(a.grant_date || a.reg_date) },
    { label: '专用权到期日', value: formatDate(a.expire_date) },
    { label: '法域 / 地区', value: a.region || '中国大陆' },
    { label: '代理机构', value: a.agency || '—' },
    { label: '取得 / 办理方式', value: [a.acquire, a.handling].filter(Boolean).join(' · ') || '—' },
    { label: '初审公告日', value: formatDate(a.prelim_date) },
    { label: '注册满三年日', value: formatDate(a.three_year_date) },
    { label: '续展截止日(含宽展)', value: formatDate(a.renew_deadline) },
    { label: '证书原件', value: a.certificate || '—' },
    { label: '登记费用', value: a.fee ? `¥${a.fee}` : '—' },
    { label: '最近更新', value: [a.updated_by, formatDate(a.updated_at)].filter((x) => x && x !== '—').join(' · ') || '—' },
  ];
  if (a.type === 'patent') {
    base.push({ label: '专利类型', value: a.patent_type || '—' }, { label: '年费周期', value: a.annual_fee_md || a.annual_fee_due || '—' });
  } else if (a.type === 'software') {
    base.push({ label: '软件简称', value: a.short_name || '—' }, { label: '版本号', value: a.version_no || '—' });
  } else if (a.type === 'domain') {
    base.push({ label: '网址', value: a.url || '—' }, { label: 'ICP / 公安备案', value: [a.icp_no, a.psb_no].filter(Boolean).join(' · ') || '—' });
  }
  return base;
});

async function handleImageUpload(e) {
  const file = e.target.files?.[0];
  if (!file || !detail.value?.asset?.id) return;
  const fd = new FormData();
  fd.append('file', file);
  try {
    await apiUpload(`/api/assets/${detail.value.asset.id}/image`, fd);
    notify('图样已更新', 'success');
    await loadDetail(detail.value.asset.id);
    emit('changed');
  } catch (err) {
    notify(err.message || '图样上传失败', 'error');
  } finally {
    e.target.value = '';
  }
}

async function handleDeleteAsset() {
  const a = detail.value?.asset;
  if (!a) return;
  const ok = await askConfirm({
    title: '删除知识产权资产',
    message: `确认删除资产「${a.name}」吗？该操作不可撤销。`,
    confirmText: '确认删除',
    danger: true,
  });
  if (!ok) return;
  deleting.value = true;
  try {
    await apiFetch(`/api/assets/${a.id}`, { method: 'DELETE' });
    notify('资产已删除', 'success');
    emit('changed');
    emit('close');
  } catch (err) {
    notify(err.message || '删除失败', 'error');
  } finally {
    deleting.value = false;
  }
}

async function handleAddNote() {
  if (!noteText.value || !detail.value?.asset?.id) return;
  noteSaving.value = true;
  try {
    await apiFetch(`/api/assets/${detail.value.asset.id}/notes`, { method: 'POST', body: { content: noteText.value } });
    noteText.value = '';
    notify('已添加跟进纪要', 'success');
    await loadDetail(detail.value.asset.id);
  } catch (err) {
    notify(err.message || '提交失败', 'error');
  } finally {
    noteSaving.value = false;
  }
}

async function handleDeleteNote(nid) {
  if (!window.confirm('确认删除该条跟进纪要？')) return;
  try {
    await apiFetch(`/api/notes/${nid}`, { method: 'DELETE' });
    notify('纪要已删除', 'success');
    await loadDetail(detail.value.asset.id);
  } catch (err) {
    notify(err.message || '删除失败', 'error');
  }
}

function onEvFileChange(e) {
  evFileName.value = e.target.files?.[0]?.name || '';
}

async function handleAddEvidence() {
  if (!detail.value?.asset?.id) return;
  evSaving.value = true;
  try {
    const fd = new FormData();
    fd.append('asset_id', String(detail.value.asset.id));
    fd.append('ev_type', evForm.ev_type);
    if (evForm.period_start) fd.append('period_start', evForm.period_start);
    if (evForm.period_end) fd.append('period_end', evForm.period_end);
    if (evForm.description) fd.append('description', evForm.description);
    const f = evFileInput.value?.files?.[0];
    if (f) fd.append('file', f);
    await apiUpload('/api/evidences', fd);
    evForm.description = '';
    evFileName.value = '';
    if (evFileInput.value) evFileInput.value.value = '';
    notify('使用证据已归档', 'success');
    await loadDetail(detail.value.asset.id);
    emit('changed');
  } catch (err) {
    notify(err.message || '归档失败', 'error');
  } finally {
    evSaving.value = false;
  }
}

async function handleDeleteEvidence(evId) {
  const ok = await askConfirm({
    title: '删除使用证据',
    message: '确认删除这条使用证据归档记录？删除后无法恢复。',
    confirmText: '确认删除',
    danger: true,
  });
  if (!ok) return;
  try {
    await apiFetch(`/api/evidences/${evId}`, { method: 'DELETE' });
    notify('使用证据已删除', 'success');
    await loadDetail(detail.value.asset.id);
    emit('changed');
  } catch (err) {
    notify(err.message || '删除失败', 'error');
  }
}
</script>
