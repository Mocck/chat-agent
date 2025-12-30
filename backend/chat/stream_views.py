from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
import json, os
from channels.db import database_sync_to_async
from .models import ChatSession, ChatMessage
from user_management.authentication import CookieOrHeaderJWTAuthentication
import logging
from asgiref.sync import async_to_sync, sync_to_async
from channels.layers import get_channel_layer
from openai import OpenAI
from rest_framework.request import Request
from rag_service.rag_loader import load_vectorstore


logger = logging.getLogger(__name__)
client = OpenAI(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
)


async def _authenticate(request):
    """公共认证逻辑"""
    auth_result = await sync_to_async(
        lambda: CookieOrHeaderJWTAuthentication().authenticate(Request(request))
    )()
    if auth_result is None:
        return None, None
    return auth_result


@csrf_exempt
async def send_message(request):
    """发送用户消息并获取 AI 响应，返回 JSON"""
    if request.method != "POST":
        return JsonResponse({'detail': 'Only POST allowed'}, status=405)

    # 认证
    auth_result = await _authenticate(request)
    if auth_result[0] is None:
        return JsonResponse({'detail': 'Unauthorized'}, status=401)
    user, _ = auth_result

    # 解析请求体
    try:
        data = json.loads(request.body)
        session_id = data.get("session_id")
        content = data.get("content")
    except Exception:
        return JsonResponse({'detail': 'Invalid JSON'}, status=400)

    if not session_id or not content:
        return JsonResponse({'detail': 'Missing parameters'}, status=400)

    # 获取 session
    try:
        session = await database_sync_to_async(ChatSession.objects.get)(
            id=session_id, user=user
        )
    except ChatSession.DoesNotExist:
        return JsonResponse({'detail': 'Session not found'}, status=404)

    # 创建用户消息
    try:
        user_msg = await database_sync_to_async(ChatMessage.objects.create)(
            session=session, role="user", content=content
        )
    except Exception as e:
        return JsonResponse({'detail': f'Save error: {str(e)}'}, status=500)

    # 获取 AI 响应
    ai_response = await sync_to_async(get_ai_response)(session.id, user)

    return JsonResponse({
        'user_message': {
            'id': user_msg.id,
            'role': user_msg.role,
            'content': user_msg.content,
            'created_at': user_msg.created_at.isoformat()
        },
        'ai_message': ai_response,
        'session_id': session.id
    })


def get_ai_response(session_id, user):
    """获取 AI 响应（流式推送到 WebSocket）"""
    logger.info(f"开始生成 AI 回复...")

    try:
        session = ChatSession.objects.get(id=session_id, user=user)
    except ChatSession.DoesNotExist:
        return {'error': 'Session not found'}

    # 获取会话历史
    messages = ChatMessage.objects.filter(session=session).order_by('created_at')
    chat_history = [
        {"role": msg.role, "content": msg.content}
        for msg in messages
    ]

    # RAG 检索：获取最后一条用户消息作为查询
    user_query = chat_history[-1]["content"] if chat_history and chat_history[-1]["role"] == "user" else ""
    rag_context = ""

    if user_query:
        try:
            vectorstore = load_vectorstore()
            if vectorstore:
                docs = vectorstore.similarity_search(user_query, k=3)
                rag_context = "\n\n".join([doc.page_content for doc in docs])
                print(f"RAG 检索到 {len(docs)} 个相关文档")
        except Exception as e:
            print(f"RAG 检索失败: {e}")

    # 如果有 RAG 上下文，添加到消息历史中
    if rag_context:
        system_message = {
            "role": "system",
            "content": f"参考以下文档回答用户问题：\n\n{rag_context}"
        }
        chat_history.insert(0, system_message)

    channel_layer = get_channel_layer()
    group_name = f"chat_{session_id}"
    full_content = ""

    # 生成唯一的 stream_id
    import time
    stream_id = f"stream-{session_id}-{int(time.time() * 1000)}"

    try:
        # 调用 OpenAI API（流式）
        logger.info(f"调用 AI API (流式)...")
        response = client.chat.completions.create(
            model="qwen-plus",
            messages=chat_history,
            stream=True,
            temperature=0.7,
            max_tokens=2000
        )

        # 流式推送每个 chunk
        for chunk in response:
            if chunk.choices and chunk.choices[0].delta.content:
                content = chunk.choices[0].delta.content
                full_content += content
                async_to_sync(channel_layer.group_send)(
                    group_name,
                    {
                        "type": "chat_message",
                        "message": {
                            "role": "assistant",
                            "content": content,
                            "stream_id": stream_id
                        }
                    }
                )

        # 发送完成信号
        async_to_sync(channel_layer.group_send)(
            group_name,
            {
                "type": "chat_message",
                "message": {
                    "role": "assistant",
                    "content": "",
                    "stream_id": stream_id,
                    "done": True
                }
            }
        )
        logger.info(f"AI 生成完成，长度: {len(full_content)}")

        # 保存完整 AI 消息到数据库
        ai_msg = ChatMessage.objects.create(
            session=session,
            role='assistant',
            content=full_content
        )
        session.updated_at = ai_msg.created_at
        session.save(update_fields=['updated_at'])
        logger.info(f"✓ AI 消息已保存")

        return {
            'id': ai_msg.id,
            'role': 'assistant',
            'content': full_content,
            'created_at': ai_msg.created_at.isoformat()
        }

    except Exception as e:
        logger.exception(f"AI 生成失败: {e}")
        return {'error': str(e)}
