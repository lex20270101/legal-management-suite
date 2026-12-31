<template>
  <div>
  <Transition name="drawer-backdrop">
    <div
      v-if="open"
      class="fixed inset-0 z-50 bg-black/25 backdrop-blur-[4px] flex items-center justify-center p-4"
      @click.self="$emit('close')"
    >
      <Transition name="modal-spring" appear>
        <div class="w-full max-w-[720px] max-h-[88vh] bg-white border border-[#E5E7EB] rounded-[20px] shadow-[0_28px_80px_-20px_rgba(17,17,17,0.28)] flex flex-col overflow-hidden">
          <!-- Header -->
          <div class="flex items-center justify-between px-6 py-4 border-b border-[#EFEFF4] shrink-0">
            <h2 class="text-[16px] font-semibold text-[#111111]">
              {{ isEdit ? '编辑知识产权资产' : '新建知识产权资产' }}
            </h2>
            <button
              type="button"
              class="w-8 h-8 rounded-full hover:bg-[#F5F5F7] flex items-center justify-center text-[#6E6E73] hover:text-[#111111] transition cursor-pointer"
              @click="$emit('close')"
            >
              <X class="w-4 h-4" :stroke-width="1.75" />
            </button>
          </div>

          <!-- Form Body -->
          <form class="flex-1 overflow-y-auto px-6 py-5 space-y-5" @submit.prevent="handleSave">
            <!-- 公盘知产文件夹自动填表（新建与编辑均可调用，仅只读解析） -->
            <div class="p-4 rounded-2xl bg-[#F9FAFB] border border-[#E5E7EB] space-y-3">
              <div class="flex items-center justify-between gap-2 flex-wrap">
                <div class="flex items-center gap-2 text-[13px] font-semibold text-[#18181B]">
                  <FolderSearch class="w-4 h-4 text-[#4F46E5] shrink-0" :stroke-width="1.75" />
                  <span>从公盘知产文件夹自动填表</span>
                </div>
                <span class="text-[11px] text-[#6E6E73]">仅本地只读扫描证书、受理通知书等文档并支持核对</span>
              </div>

              <div class="flex items-center gap-2 flex-wrap sm:flex-nowrap">
                <input
                  v-model.trim="directArchivePath"
                  type="text"
                  placeholder="可粘贴公盘知产目录路径（如 \\fileserver\legal-archive\ip\...）或点击右侧选择"
                  class="flex-1 min-w-0 h-9 px-3 rounded-[10px] bg-white border border-[#E5E7EB] text-[12px] text-[#18181B] focus:outline-none focus:border-[#4F46E5]"
                  @keydown.enter.prevent="extractDirectPath"
                />
                <button
                  type="button"
                  class="h-9 px-3.5 rounded-full bg-white border border-[#E5E7EB] text-[12px] font-medium text-[#18181B] hover:bg-[#F5F5F7] shrink-0 cursor-pointer inline-flex items-center gap-1.5"
                  @click="pickerOpen = true"
                >
                  <FolderSearch class="w-3.5 h-3.5 text-[#4F46E5]" :stroke-width="1.75" />
                  <span>选择公盘文件夹</span>
                </button>
                <button
                  v-if="directArchivePath"
                  type="button"
                  :disabled="extractingDirect"
                  class="h-9 px-4 rounded-full bg-[#4F46E5] hover:bg-[#4338CA] disabled:opacity-50 text-white text-[12px] font-medium shrink-0 cursor-pointer inline-flex items-center gap-1.5"
                  @click="extractDirectPath"
                >
                  <Loader2 v-if="extractingDirect" class="w-3.5 h-3.5 animate-spin" :stroke-width="1.75" />
                  <span>{{ extractingDirect ? '识别中...' : '读取并填表' }}</span>
                </button>
              </div>

              <div
                v-if="extractMeta"
                class="rounded-[10px] px-3 py-2.5 border flex flex-wrap items-center justify-between gap-2 text-[12px]"
                :class="extractReviewed ? 'bg-[#F0FDF4] border-[#BBF7D0] text-[#15803D]' : 'bg-[#EEF2FF] border-[#C7D2FE] text-[#3730A3]'"
              >
                <div class="flex items-center gap-2 min-w-0">
                  <CheckCircle2 v-if="extractReviewed" class="w-4 h-4 shrink-0 text-[#15803D]" :stroke-width="1.75" />
                  <span>
                    已扫描 {{ extractMeta.scannedCount }} 份文件（{{ extractMeta.elapsedMs }}ms），自动预填 {{ extractMeta.matchedCount }} 项；
                    <strong class="font-semibold">{{ extractReviewed ? '已完成人工核对' : '请核对下方紫蓝高亮字段' }}</strong>
                  </span>
                </div>
                <div class="flex items-center gap-2 shrink-0">
                  <button
                    v-if="!extractReviewed"
                    type="button"
                    class="h-7 px-3 rounded-full bg-[#4F46E5] hover:bg-[#4338CA] text-white text-[11px] font-medium cursor-pointer"
                    @click="markAllReviewed"
                  >
                    确认全部已核对
                  </button>
                  <button
                    type="button"
                    class="h-7 px-3 rounded-full bg-white border border-[#E5E7EB] hover:bg-[#F5F5F7] text-[#18181B] text-[11px] font-medium cursor-pointer inline-flex items-center gap-1"
                    @click="undoExtract"
                  >
                    <RotateCcw class="w-3 h-3" :stroke-width="1.75" />
                    <span>撤销填充</span>
                  </button>
                </div>
              </div>

              <div
                v-if="extractMeta?.ocrNeededFiles?.length"
                class="rounded-[10px] px-3 py-2 bg-[#FFFAEB] border border-[#FEDF89] text-[12px] text-[#92400E] flex items-start gap-2"
              >
                <AlertTriangle class="w-4 h-4 text-[#B45309] shrink-0 mt-0.5" :stroke-width="1.75" />
                <div>
                  <span class="font-semibold">扫描件提示：</span>
                  以下文件为纯图片扫描件（暂未提取文字），对应要素请对照原件核对补全：{{ extractMeta.ocrNeededFiles.slice(0, 4).join('；') }}{{ extractMeta.ocrNeededFiles.length > 4 ? ` 等 ${extractMeta.ocrNeededFiles.length} 份` : '' }}
                </div>
              </div>
            </div>

            <!-- Type & Basic -->
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">权利类型 *</label>
                <select
                  v-model="form.type"
                  :disabled="isEdit"
                  class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] text-[#111111] disabled:opacity-60 focus:outline-none focus:bg-white focus:border-[#4F46E5]"
                  :class="autoFilledClass('type')"
                  :title="autoFilledTitle('type')"
                >
                  <option v-for="(label, key) in assetTypes" :key="key" :value="key">{{ label }}</option>
                </select>
              </div>

              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">法律状态</label>
                <select
                  v-model="form.status"
                  class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] text-[#111111] focus:outline-none focus:bg-white focus:border-[#4F46E5]"
                  :class="autoFilledClass('status')"
                  :title="autoFilledTitle('status')"
                >
                  <option value="">未填写</option>
                  <option v-for="s in statuses" :key="s" :value="s">{{ s }}</option>
                </select>
              </div>

              <div class="sm:col-span-2">
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">资产名称 *</label>
                <input
                  v-model.trim="form.name"
                  type="text"
                  required
                  placeholder="请输入商标名称、专利名称或作品名称"
                  class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] text-[#111111] focus:outline-none focus:bg-white focus:border-[#4F46E5]"
                  :class="autoFilledClass('name')"
                  :title="autoFilledTitle('name')"
                />
                <div
                  v-if="dupWarning.length"
                  class="mt-2 p-3 rounded-[10px] bg-[#FFFAEB] border border-[#FEDF89] text-[12px] text-[#B54708] flex items-start gap-2"
                >
                  <AlertTriangle class="w-4 h-4 shrink-0 mt-0.5" :stroke-width="1.75" />
                  <div>
                    <span class="font-medium">发现同名/近似归档记录：</span>
                    <span v-for="(d, idx) in dupWarning" :key="d.id">
                      {{ d.name }}（{{ d.reg_no || '无号' }} · {{ d.status }}）{{ idx < dupWarning.length - 1 ? '、' : '' }}
                    </span>
                  </div>
                </div>
              </div>

              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">注册号 / 申请号</label>
                <input
                  v-model.trim="form.reg_no"
                  type="text"
                  placeholder="如：65432100"
                  class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] text-[#111111] num-tabular focus:outline-none focus:bg-white focus:border-[#4F46E5]"
                  :class="autoFilledClass('reg_no')"
                  :title="autoFilledTitle('reg_no')"
                />
              </div>

              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">权利主体</label>
                <input
                  v-model.trim="form.owner"
                  list="ip-owners-list"
                  type="text"
                  placeholder="选择或输入权利人"
                  class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] text-[#111111] focus:outline-none focus:bg-white focus:border-[#4F46E5]"
                  :class="autoFilledClass('owner')"
                  :title="autoFilledTitle('owner')"
                />
                <datalist id="ip-owners-list">
                  <option v-for="o in owners" :key="o" :value="o" />
                </datalist>
              </div>

              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">申请人</label>
                <input
                  v-model.trim="form.applicant"
                  type="text"
                  placeholder="若与权利人不同可填写"
                  class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] text-[#111111] focus:outline-none focus:bg-white focus:border-[#4F46E5]"
                  :class="autoFilledClass('applicant')"
                  :title="autoFilledTitle('applicant')"
                />
              </div>

              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">法域 / 地区</label>
                <select
                  v-model="form.region"
                  class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] text-[#111111] focus:outline-none focus:bg-white focus:border-[#4F46E5]"
                  :class="autoFilledClass('region')"
                  :title="autoFilledTitle('region')"
                >
                  <option value="">默认</option>
                  <option v-for="r in regions" :key="r" :value="r">{{ r }}</option>
                </select>
              </div>

              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">取得方式</label>
                <select
                  v-model="form.acquire"
                  class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] text-[#111111] focus:outline-none focus:bg-white focus:border-[#4F46E5]"
                  :class="autoFilledClass('acquire')"
                  :title="autoFilledTitle('acquire')"
                >
                  <option value="">未填写</option>
                  <option v-for="a in acquires" :key="a" :value="a">{{ a }}</option>
                </select>
              </div>

              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">代理机构</label>
                <input
                  v-model.trim="form.agency"
                  list="ip-agencies-list"
                  type="text"
                  placeholder="选择或输入代理机构"
                  class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] text-[#111111] focus:outline-none focus:bg-white focus:border-[#4F46E5]"
                  :class="autoFilledClass('agency')"
                  :title="autoFilledTitle('agency')"
                />
                <datalist id="ip-agencies-list">
                  <option v-for="ag in agencies" :key="ag" :value="ag" />
                </datalist>
              </div>

              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">申请日期</label>
                <input
                  v-model="form.apply_date"
                  type="date"
                  class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] text-[#111111] num-tabular focus:outline-none focus:bg-white focus:border-[#4F46E5]"
                  :class="autoFilledClass('apply_date')"
                  :title="autoFilledTitle('apply_date')"
                />
              </div>

              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">注册 / 授权 / 登记日</label>
                <input
                  v-model="form.grant_date"
                  type="date"
                  class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] text-[#111111] num-tabular focus:outline-none focus:bg-white focus:border-[#4F46E5]"
                  :class="autoFilledClass('grant_date')"
                  :title="autoFilledTitle('grant_date')"
                />
              </div>

              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">专用权到期日</label>
                <input
                  v-model="form.expire_date"
                  type="date"
                  class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] text-[#111111] num-tabular focus:outline-none focus:bg-white focus:border-[#4F46E5]"
                  :class="autoFilledClass('expire_date')"
                  :title="autoFilledTitle('expire_date')"
                />
              </div>
            </div>

            <!-- Type-Specific Fields -->
            <div v-if="form.type === 'trademark'" class="p-4 rounded-2xl bg-[#F9FAFB] border border-[#EFEFF4] space-y-4">
              <div class="text-[12px] font-semibold text-[#6E6E73]">商标专属信息</div>
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">国际分类 (1–45 类)</label>
                  <select
                    v-model.number="form.tm_class"
                    class="w-full h-10 px-3 rounded-[10px] bg-white border border-[#E5E7EB] text-[13px] text-[#111111] focus:outline-none focus:border-[#4F46E5]"
                    :class="autoFilledClass('tm_class')"
                    :title="autoFilledTitle('tm_class')"
                  >
                    <option value="">请选择分类</option>
                    <option v-for="c in tmClasses" :key="c.id" :value="c.id">{{ c.name }}</option>
                  </select>
                </div>
                <div>
                  <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">初审公告日</label>
                  <input
                    v-model="form.prelim_date"
                    type="date"
                    class="w-full h-10 px-3 rounded-[10px] bg-white border border-[#E5E7EB] text-[13px] text-[#111111] num-tabular focus:outline-none focus:border-[#4F46E5]"
                    :class="autoFilledClass('prelim_date')"
                    :title="autoFilledTitle('prelim_date')"
                  />
                </div>
                <div class="sm:col-span-2">
                  <div class="flex items-center justify-between mb-1.5">
                    <label class="text-[12px] font-medium text-[#6E6E73]">核准商品 / 服务项</label>
                    <button type="button" class="text-[11px] text-[#4F46E5] hover:underline whitespace-nowrap cursor-pointer" @click="formatAssetField('goods')">整理编号</button>
                  </div>
                  <textarea
                    ref="goodsInputEl"
                    v-model="form.goods"
                    rows="2"
                    placeholder="填写核准注册的商品或服务小项（支持 1. / 2. 自动续编）"
                    class="w-full p-3 rounded-[10px] bg-white border border-[#E5E7EB] text-[13px] text-[#111111] focus:outline-none focus:border-[#4F46E5]"
                    :class="autoFilledClass('goods')"
                    :title="autoFilledTitle('goods')"
                    @blur="formatAssetField('goods')"
                    @keydown.enter="onAssetNumberedEnter('goods', $event)"
                  ></textarea>
                </div>
              </div>
            </div>

            <div v-else-if="form.type === 'patent'" class="p-4 rounded-2xl bg-[#F9FAFB] border border-[#EFEFF4] space-y-4">
              <div class="text-[12px] font-semibold text-[#6E6E73]">专利专属信息</div>
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">专利类型</label>
                  <select
                    v-model="form.patent_type"
                    class="w-full h-10 px-3 rounded-[10px] bg-white border border-[#E5E7EB] text-[13px] text-[#111111] focus:outline-none focus:border-[#4F46E5]"
                    :class="autoFilledClass('patent_type')"
                    :title="autoFilledTitle('patent_type')"
                  >
                    <option value="">请选择</option>
                    <option value="发明专利">发明专利</option>
                    <option value="实用新型">实用新型</option>
                    <option value="外观设计">外观设计</option>
                  </select>
                </div>
                <div>
                  <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">年费月日 (MM-DD)</label>
                  <input
                    v-model.trim="form.annual_fee_md"
                    type="text"
                    placeholder="例如 06-15"
                    class="w-full h-10 px-3 rounded-[10px] bg-white border border-[#E5E7EB] text-[13px] text-[#111111] num-tabular focus:outline-none focus:border-[#4F46E5]"
                  />
                </div>
              </div>
            </div>

            <div v-else-if="form.type === 'software'" class="p-4 rounded-2xl bg-[#F9FAFB] border border-[#EFEFF4] space-y-4">
              <div class="text-[12px] font-semibold text-[#6E6E73]">软件著作权信息</div>
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">软件简称</label>
                  <input
                    v-model.trim="form.short_name"
                    type="text"
                    class="w-full h-10 px-3 rounded-[10px] bg-white border border-[#E5E7EB] text-[13px] text-[#111111] focus:outline-none focus:border-[#4F46E5]"
                  />
                </div>
                <div>
                  <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">版本号</label>
                  <input
                    v-model.trim="form.version_no"
                    type="text"
                    placeholder="如 V1.0"
                    class="w-full h-10 px-3 rounded-[10px] bg-white border border-[#E5E7EB] text-[13px] text-[#111111] focus:outline-none focus:border-[#4F46E5]"
                  />
                </div>
              </div>
            </div>

            <div v-else-if="form.type === 'domain'" class="p-4 rounded-2xl bg-[#F9FAFB] border border-[#EFEFF4] space-y-4">
              <div class="text-[12px] font-semibold text-[#6E6E73]">域名与备案信息</div>
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">网址 / 域名</label>
                  <input
                    v-model.trim="form.url"
                    type="text"
                    class="w-full h-10 px-3 rounded-[10px] bg-white border border-[#E5E7EB] text-[13px] text-[#111111] focus:outline-none focus:border-[#4F46E5]"
                  />
                </div>
                <div>
                  <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">ICP 备案号</label>
                  <input
                    v-model.trim="form.icp_no"
                    type="text"
                    class="w-full h-10 px-3 rounded-[10px] bg-white border border-[#E5E7EB] text-[13px] text-[#111111] focus:outline-none focus:border-[#4F46E5]"
                  />
                </div>
              </div>
            </div>

            <div>
              <div class="flex items-center justify-between mb-1.5">
                <label class="text-[12px] font-medium text-[#6E6E73]">备注说明</label>
                <button type="button" class="text-[11px] text-[#4F46E5] hover:underline whitespace-nowrap cursor-pointer" @click="formatAssetField('remark')">整理编号</button>
              </div>
              <textarea
                ref="remarkInputEl"
                v-model="form.remark"
                rows="2"
                placeholder="补充其他跟进信息或限制条件（支持 1. / 2. 自动续编）"
                class="w-full p-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] text-[#111111] focus:outline-none focus:bg-white focus:border-[#4F46E5]"
                :class="autoFilledClass('remark')"
                :title="autoFilledTitle('remark')"
                @blur="formatAssetField('remark')"
                @keydown.enter="onAssetNumberedEnter('remark', $event)"
              ></textarea>
            </div>

            <div v-if="assetAudit.anomalies.length || assetAudit.missing.length" class="p-3.5 rounded-[10px] bg-[#FFFAEB] border border-[#FEDF89] text-[12px] text-[#92400E] space-y-1.5">
              <div v-if="assetAudit.anomalies.length" class="space-y-1">
                <div class="font-semibold text-[#B45309]">台账核查提示（疑似填错）：</div>
                <div v-for="(item, idx) in assetAudit.anomalies" :key="idx">· {{ item.msg }}</div>
              </div>
              <div v-if="assetAudit.missing.length">
                <span class="font-semibold text-[#B45309]">建议补全漏填项：</span>{{ assetAudit.missing.join('、') }}
              </div>
            </div>

            <div v-if="errorMsg" class="p-3 rounded-[10px] bg-[#FEF3F2] border border-[#FECDCA] text-[13px] text-[#B42318]">
              {{ errorMsg }}
            </div>

            <div class="pt-2 flex items-center justify-end gap-2.5">
              <button
                type="button"
                class="h-9 px-4 rounded-full bg-white border border-[#E5E7EB] text-[13px] font-medium text-[#374151] press-detent cursor-pointer"
                @click="$emit('close')"
              >
                取消
              </button>
              <button
                type="submit"
                :disabled="saving"
                class="h-9 px-5 rounded-full bg-[#4F46E5] hover:bg-[#4338CA] disabled:opacity-60 text-white text-[13px] font-medium inline-flex items-center gap-1.5 press-detent cursor-pointer"
              >
                <Loader2 v-if="saving" class="w-3.5 h-3.5 animate-spin" :stroke-width="1.75" />
                <span>{{ saving ? '正在保存...' : isEdit ? '保存更改' : '确认创建' }}</span>
              </button>
            </div>
          </form>
        </div>
      </Transition>
    </div>
  </Transition>
  <ArchiveFolderPickerModal
    :open="pickerOpen"
    @close="pickerOpen = false"
    @extracted="applyExtracted"
  />
  </div>
</template>

<script setup>
import { computed, nextTick, reactive, ref, watch } from 'vue';
import { AlertTriangle, CheckCircle2, FolderSearch, Loader2, RotateCcw, X } from 'lucide-vue-next';
import { apiFetch, authState, notify } from '../api/client';
import { auditAssetRecord, normalizeNumberedText } from '../utils/assetValidation';
import ArchiveFolderPickerModal from './ArchiveFolderPickerModal.vue';

const props = defineProps({
  open: Boolean,
  asset: { type: Object, default: null },
});
const emit = defineEmits(['close', 'saved']);

const saving = ref(false);
const errorMsg = ref('');
const dupWarning = ref([]);
const goodsInputEl = ref(null);
const remarkInputEl = ref(null);
const pickerOpen = ref(false);
const directArchivePath = ref('');
const extractingDirect = ref(false);
const extractMeta = ref(null);
const extractReviewed = ref(false);
const preExtractSnapshot = ref(null);
const autoFilledFields = reactive({});

function autoFilledClass(field) {
  if (autoFilledFields[field] && !extractReviewed.value) {
    return '!bg-indigo-50/40 !border-[#4F46E5] ring-1 ring-indigo-200';
  }
  return '';
}

function autoFilledTitle(field) {
  return autoFilledFields[field] ? `自动识别来源：${autoFilledFields[field]}` : undefined;
}

function formatAssetField(key) {
  if (form[key]) form[key] = normalizeNumberedText(form[key]);
}

function onAssetNumberedEnter(fieldKey, e) {
  const el = e.target;
  if (!el || typeof el.selectionStart !== 'number') return;
  const pos = el.selectionStart;
  const text = String(form[fieldKey] || '');
  const lineStart = text.lastIndexOf('\n', pos - 1) + 1;
  const lineBeforeCursor = text.slice(lineStart, pos);
  const m = lineBeforeCursor.match(/^\s*(\d+)\s*[\.．、\)\）]\s*(.+)$/);
  if (!m) return;
  e.preventDefault();
  const nextPrefix = `\n${Number(m[1]) + 1}. `;
  form[fieldKey] = text.slice(0, pos) + nextPrefix + text.slice(el.selectionEnd);
  const nextPos = pos + nextPrefix.length;
  const refMap = { goods: goodsInputEl, remark: remarkInputEl };
  nextTick(() => {
    const targetEl = refMap[fieldKey]?.value;
    if (targetEl) {
      targetEl.selectionStart = nextPos;
      targetEl.selectionEnd = nextPos;
    }
  });
}

const form = reactive({
  type: 'trademark',
  name: '',
  reg_no: '',
  owner: '',
  applicant: '',
  region: '中国大陆',
  status: '注册申请中',
  acquire: '原始取得',
  agency: '',
  apply_date: '',
  grant_date: '',
  expire_date: '',
  remark: '',
  tm_class: '',
  prelim_date: '',
  goods: '',
  patent_type: '',
  annual_fee_md: '',
  short_name: '',
  version_no: '',
  url: '',
  icp_no: '',
});

const isEdit = computed(() => Boolean(props.asset?.id));
const assetTypes = computed(() => authState.meta?.asset_types || { trademark: '商标', patent: '专利', copyright: '作品著作权', software: '软件著作权', domain: '域名' });
const statuses = computed(() => authState.meta?.statuses || ['已注册', '注册申请中', '初审公告', '驳回复审中', '已登记', '已失效']);
const regions = computed(() => authState.meta?.regions || ['中国大陆', '中国香港', '中国澳门', '中国台湾']);
const acquires = computed(() => authState.meta?.acquires || ['原始取得', '转让取得', '继受取得']);
const owners = computed(() => authState.meta?.owners || []);
const agencies = computed(() => (authState.meta?.agencies || []).map((a) => a.name));
const tmClasses = computed(() => authState.meta?.tm_classes || []);
const assetAudit = computed(() => auditAssetRecord(form));

watch(
  () => [props.open, props.asset],
  () => {
    if (!props.open) return;
    errorMsg.value = '';
    dupWarning.value = [];
    pickerOpen.value = false;
    directArchivePath.value = '';
    extractMeta.value = null;
    extractReviewed.value = false;
    preExtractSnapshot.value = null;
    for (const k of Object.keys(autoFilledFields)) delete autoFilledFields[k];
    const a = props.asset;
    form.type = a?.type || 'trademark';
    form.name = a?.name || '';
    form.reg_no = a?.reg_no || '';
    form.owner = a?.owner || '';
    form.applicant = a?.applicant || '';
    form.region = a?.region || '中国大陆';
    form.status = a?.status || '注册申请中';
    form.acquire = a?.acquire || '原始取得';
    form.agency = a?.agency || '';
    form.apply_date = (a?.apply_date || '').slice(0, 10);
    form.grant_date = (a?.grant_date || a?.reg_date || '').slice(0, 10);
    form.expire_date = (a?.expire_date || '').slice(0, 10);
    form.remark = a?.remark || '';
    form.tm_class = a?.tm_class || '';
    form.prelim_date = (a?.prelim_date || '').slice(0, 10);
    form.goods = a?.goods || a?.goods_services || '';
    form.patent_type = a?.patent_type || '';
    form.annual_fee_md = a?.annual_fee_md || '';
    form.short_name = a?.short_name || '';
    form.version_no = a?.version_no || '';
    form.url = a?.url || '';
    form.icp_no = a?.icp_no || '';
  },
  { immediate: true }
);

let dupTimer = null;
watch(
  () => [form.name, form.type, form.tm_class],
  () => {
    clearTimeout(dupTimer);
    if (!props.open || isEdit.value || form.name.trim().length < 2) {
      dupWarning.value = [];
      return;
    }
    dupTimer = setTimeout(async () => {
      try {
        const res = await apiFetch('/api/assets/check-duplicate', {
          params: { name: form.name.trim(), type: form.type, tm_class: form.tm_class || '' },
        });
        dupWarning.value = res?.items || [];
      } catch {
        dupWarning.value = [];
      }
    }, 300);
  }
);

function applyExtracted(res) {
  if (!res || typeof res !== 'object') return;
  errorMsg.value = '';
  preExtractSnapshot.value = { ...form };
  for (const k of Object.keys(autoFilledFields)) delete autoFilledFields[k];
  extractReviewed.value = false;

  const f = res.fields || {};
  const sources = res.sources || {};
  const strKeys = ['type', 'name', 'reg_no', 'owner', 'applicant', 'region', 'status', 'acquire', 'agency', 'apply_date', 'grant_date', 'expire_date', 'prelim_date', 'goods', 'patent_type', 'annual_fee_md', 'short_name', 'version_no', 'url', 'icp_no', 'remark'];
  let filledCnt = 0;
  for (const k of strKeys) {
    if (f[k] !== undefined && f[k] !== null && String(f[k]).trim() !== '') {
      form[k] = String(f[k]).trim();
      autoFilledFields[k] = sources[k] || '公盘文档识别';
      filledCnt += 1;
    }
  }
  if (f.tm_class !== undefined && f.tm_class !== null && f.tm_class !== '') {
    form.tm_class = Number(f.tm_class);
    autoFilledFields.tm_class = sources.tm_class || '公盘文档识别';
    filledCnt += 1;
  }
  if (res.folder_path) directArchivePath.value = res.folder_path;
  extractMeta.value = {
    folderPath: res.folder_path || res.rel || '',
    scannedCount: (res.scanned_files || []).length,
    matchedCount: filledCnt,
    elapsedMs: res.elapsed_ms || 0,
    ocrNeededFiles: res.ocr_needed_files || [],
  };
  notify(`已自动预填 ${filledCnt} 项字段，请核对高亮内容`, 'success');
}

async function extractDirectPath() {
  if (!directArchivePath.value) {
    pickerOpen.value = true;
    return;
  }
  extractingDirect.value = true;
  errorMsg.value = '';
  try {
    const res = await apiFetch('/api/archive/extract', {
      method: 'POST',
      body: { raw_path: directArchivePath.value },
    });
    applyExtracted(res);
  } catch (err) {
    errorMsg.value = err.message || '读取公盘路径失败';
  } finally {
    extractingDirect.value = false;
  }
}

function undoExtract() {
  if (preExtractSnapshot.value) {
    Object.assign(form, preExtractSnapshot.value);
  }
  for (const k of Object.keys(autoFilledFields)) delete autoFilledFields[k];
  preExtractSnapshot.value = null;
  extractMeta.value = null;
  extractReviewed.value = false;
  notify('已撤销自动预填内容', 'info');
}

function markAllReviewed() {
  extractReviewed.value = true;
  notify('已确认全部预填字段核对无误', 'success');
}

async function handleSave() {
  if (!form.name.trim()) return;
  formatAssetField('goods');
  formatAssetField('remark');
  saving.value = true;
  errorMsg.value = '';
  try {
    const payload = {
      type: form.type,
      name: form.name,
      reg_no: form.reg_no || null,
      owner: form.owner || null,
      applicant: form.applicant || null,
      region: form.region || null,
      status: form.status || null,
      acquire: form.acquire || null,
      agency: form.agency || null,
      apply_date: form.apply_date || null,
      grant_date: form.grant_date || null,
      expire_date: form.expire_date || null,
      remark: form.remark || null,
    };
    if (form.type === 'trademark') {
      payload.tm_class = form.tm_class ? Number(form.tm_class) : null;
      payload.prelim_date = form.prelim_date || null;
      payload.goods = form.goods || null;
    } else if (form.type === 'patent') {
      payload.patent_type = form.patent_type || null;
      payload.annual_fee_md = form.annual_fee_md || null;
    } else if (form.type === 'software') {
      payload.short_name = form.short_name || null;
      payload.version_no = form.version_no || null;
    } else if (form.type === 'domain') {
      payload.url = form.url || null;
      payload.icp_no = form.icp_no || null;
    }

    let saved;
    if (isEdit.value) {
      saved = await apiFetch(`/api/assets/${props.asset.id}`, { method: 'PUT', body: payload });
      notify('资产信息已更新', 'success');
    } else {
      saved = await apiFetch('/api/assets', { method: 'POST', body: payload });
      notify('已新建知识产权资产', 'success');
    }
    emit('saved', saved?.asset || saved?.row || saved);
    emit('close');
  } catch (err) {
    errorMsg.value = err.message || '保存失败';
  } finally {
    saving.value = false;
  }
}
</script>
