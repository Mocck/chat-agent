<template>
  <div class="flex h-[calc(100vh-3.5rem)] bg-gray-100">
    <aside class="w-64 bg-white border-r shadow-sm p-4 flex flex-col">
      <button @click="goHome" class="mb-4 w-full bg-gray-100 hover:bg-blue-100 text-gray-700 font-medium py-2 rounded-lg transition flex items-center justify-center gap-2">
        🏠 返回首页
      </button>

      <div class="flex items-center justify-between mb-4">
        <h2 class="text-lg font-semibold text-gray-700">聊天列表</h2>
        <button @click="openCreateDialog = true" class="text-sm bg-blue-500 hover:bg-blue-600 text-white px-2 py-1 rounded-md">
          + 新建
        </button>
      </div>

      <div class="flex-1 overflow-y-auto space-y-3">
        <div v-if="sessions.length === 0" class="text-center text-gray-400 py-4 text-sm">暂无会话</div>
        <div v-for="session in sessions" :key="session.id" @click="selectSession(session)" class="p-3 rounded-lg cursor-pointer flex justify-between items-center hover:bg-blue-100 transition group" :class="{'bg-blue-200 font-semibold text-blue-700': currentSessionId === session.id}">
          <span class="truncate">{{ session.title || '未命名会话' }}</span>
          <button @click.stop="confirmDelete(session)" class="text-red-500 hover:text-red-700 px-1 opacity-0 group-hover:opacity-100">×</button>
        </div>
      </div>
    </aside>

    <main class="flex-1 flex flex-col relative">
      <div class="flex-1 overflow-y-auto p-6 space-y-6" ref="messagesRef">
        <div v-if="!currentSessionId" class="text-center text-gray-500 mt-10">
          👈 请选择或新建一个会话
        </div>

        <template v-else>
          <div v-for="msg in messages" :key="msg.id" class="flex flex-col" :class="msg.role === 'user' ? 'items-end' : 'items-start'">
            <div class="max-w-[75%] px-4 py-2 rounded-xl shadow text-sm whitespace-pre-wrap" :class="msg.role === 'user' ? 'bg-blue-500 text-white rounded-br-none' : 'bg-gray-200 text-gray-800 rounded-bl-none'">
              {{ msg.content }}
            </div>
          </div>
        </template>

        <div v-if="isAITyping" class="ai-typing">
          <div class="dot"></div>
          <div class="dot"></div>
          <div class="dot"></div>
        </div>
      </div>

      <div class="border-t bg-white p-4 flex items-center space-x-2">
        <input v-model="input" type="text" placeholder="输入消息..." class="flex-1 border rounded-lg px-4 py-2 focus:outline-none focus:ring focus:ring-blue-300" @keyup.enter="onSend" :disabled="!currentSessionId || sending" />
        <button @click="onSend" :disabled="!currentSessionId || sending" class="bg-blue-500 hover:bg-blue-600 text-white px-4 py-2 rounded-lg disabled:opacity-50">
          {{ sending ? '生成中...' : '发送' }}
        </button>
      </div>
    </main>

    <div v-if="openCreateDialog" class="fixed inset-0 bg-black bg-opacity-30 flex items-center justify-center z-50">
      <div class="bg-white p-6 rounded-lg shadow-lg w-80">
        <h3 class="text-lg font-semibold mb-3">新建会话</h3>
        <input v-model="newSessionTitle" type="text" placeholder="请输入会话名称" class="w-full border px-3 py-2 rounded-lg mb-4 focus:outline-none focus:ring focus:ring-blue-300" />
        <div class="flex justify-end space-x-2">
          <button @click="openCreateDialog = false" class="px-3 py-1 text-gray-600">取消</button>
          <button @click="createSession" class="bg-blue-500 text-white px-3 py-1 rounded-md">创建</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, nextTick, watch } from 'vue'
import { useRouter } from 'vue-router'
import { http as apiClient } from '@/utils/http'
import { ElMessageBox, ElMessage } from 'element-plus'

const router = useRouter()

const sessions = ref([])
const currentSessionId = ref(null)
const messages = ref([])
const input = ref('')
const sending = ref(false)
const isAITyping = ref(false)
const openCreateDialog = ref(false)
const newSessionTitle = ref('')
const messagesRef = ref(null)

let ws = null

const connectWebSocket = (sessionId) => {
  if (ws) ws.close()

  const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const wsUrl = `${wsProtocol}//${window.location.host}/ws/chat/${sessionId}/`
  ws = new WebSocket(wsUrl)

  ws.onopen = () => console.log('WebSocket 已连接')

  ws.onclose = () => {
    console.log('WebSocket 已断开')
    isAITyping.value = false
    sending.value = false
  }

  ws.onerror = (e) => {
    console.error('WebSocket 错误', e)
    isAITyping.value = false
    sending.value = false
  }

  ws.onmessage = (event) => {
    const data = JSON.parse(event.data)
    if (data.role !== 'assistant') return

    let last = messages.value[messages.value.length - 1]
    if (!last || last.role !== 'assistant' || !last.streaming) {
      last = { id: data.stream_id, role: 'assistant', content: '', streaming: true }
      messages.value.push(last)
    }

    if (data.content) last.content += data.content

    if (data.done) {
      last.streaming = false
      isAITyping.value = false
      sending.value = false
    }

    scrollToBottom()
  }
}

const disconnectWebSocket = () => {
  if (ws) {
    ws.close()
    ws = null
  }
}

watch(currentSessionId, (newId) => {
  if (newId) connectWebSocket(newId)
  else disconnectWebSocket()
})

onUnmounted(() => disconnectWebSocket())

const scrollToBottom = async () => {
  await nextTick()
  if (messagesRef.value) messagesRef.value.scrollTop = messagesRef.value.scrollHeight
}

const loadSessions = async () => {
  try {
    const res = await apiClient.get('/chat/sessions/')
    sessions.value = Array.isArray(res) ? res : []
  } catch (e) {
    console.error('加载失败', e)
    sessions.value = []
  }
}

const selectSession = async (session) => {
  currentSessionId.value = session.id
  await loadMessages(session.id)
}

const loadMessages = async (sessionId) => {
  try {
    const res = await apiClient.get('/chat/messages/', { params: { session_id: sessionId } })
    messages.value = (Array.isArray(res) ? res : []).map(m => ({ ...m, streaming: false }))
    await scrollToBottom()
  } catch (e) {
    console.error('加载消息失败', e)
    messages.value = []
  }
}

const onSend = async () => {
  if (!currentSessionId.value || sending.value) return

  const content = input.value.trim()
  if (!content) {
    ElMessage.info('消息不能为空')
    return
  }

  sending.value = true
  isAITyping.value = true
  input.value = ''

  messages.value.push({ id: `user-${Date.now()}`, role: 'user', content })
  await nextTick()
  scrollToBottom()

  try {
    await apiClient.post('/chat/messages/send/', { session_id: currentSessionId.value, content })
  } catch (e) {
    console.error('发送失败', e)
    ElMessage.error('发送失败: ' + e.message)
    sending.value = false
    isAITyping.value = false
  }
}

const createSession = async () => {
  try {
    const title = (newSessionTitle.value || '新对话').trim()
    const res = await apiClient.post('/chat/sessions/create/', { title })
    if (res && res.id) {
      sessions.value.unshift(res)
      openCreateDialog.value = false
      newSessionTitle.value = ''
      selectSession(res)
      ElMessage.success('创建成功！')
    } else {
      ElMessage.error('创建失败：服务器返回数据无效')
    }
  } catch (e) {
    ElMessage.error('创建失败')
    console.error(e)
  }
}

const confirmDelete = async (s) => {
  try {
    await ElMessageBox.confirm(`确定删除会话 "${s.title}" 吗？`, '警告')
    await apiClient.delete(`/chat/sessions/${s.id}/`)
    sessions.value = sessions.value.filter(item => item.id !== s.id)
    if (currentSessionId.value === s.id) {
      currentSessionId.value = null
      messages.value = []
    }
    ElMessage.success('已删除')
  } catch (e) {}
}

const goHome = () => router.push('/home')

onMounted(loadSessions)
</script>

<style scoped>
.ai-typing {
  display: flex;
  gap: 6px;
  padding: 10px 16px;
  background: #f2f2f2;
  border-radius: 12px;
  width: fit-content;
  margin: 10px 0;
}
.dot {
  width: 8px;
  height: 8px;
  background: #aaa;
  border-radius: 50%;
  animation: typing 1.2s infinite ease-in-out;
}
.dot:nth-child(2) { animation-delay: 0.2s; }
.dot:nth-child(3) { animation-delay: 0.4s; }

@keyframes typing {
  0%, 100% { opacity: 0.2; transform: translateY(0); }
  50% { opacity: 1; transform: translateY(-4px); }
}
</style>
