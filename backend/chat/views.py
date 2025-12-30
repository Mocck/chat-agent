from rest_framework.decorators import api_view, permission_classes, authentication_classes
from rest_framework.response import Response
from rest_framework import status
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import ensure_csrf_cookie,csrf_exempt
from channels.db import database_sync_to_async
from asgiref.sync import async_to_sync, sync_to_async
from channels.layers import get_channel_layer
from .models import ChatSession, ChatMessage
from .serializers import ChatSessionSerializer, ChatMessageSerializer



# 创建会话
@api_view(['POST'])
def create_session(request):
    title = request.data.get('title', '新会话')
    session = ChatSession.objects.create(user=request.user, title=title)
    return Response(ChatSessionSerializer(session).data, status=status.HTTP_201_CREATED)


# 列出我的会话
@api_view(['GET'])
def list_sessions(request):
    sessions = ChatSession.objects.filter(user=request.user, is_deleted=False).order_by('-updated_at')
    return Response(ChatSessionSerializer(sessions, many=True).data)


# 删除会话
@api_view(['DELETE'])
def delete_session(request, id):
    try:
        session = ChatSession.objects.get(id=id, user=request.user)
        session.is_deleted = True
        session.save(update_fields=['is_deleted'])
        return Response({'detail': '会话已删除'}, status=status.HTTP_200_OK)
    except ChatSession.DoesNotExist:
        return Response({'detail': '会话不存在'}, status=status.HTTP_404_NOT_FOUND)


# ✅ 查询某个session的全部message， GET /api/chat/messages/?sessionId=3
@api_view(['GET'])
def list_messages(request):
    session_id = request.query_params.get('session_id')  # ✅ 从URL参数取
    if not session_id:
        return Response({'detail': '缺少 session_id'}, status=status.HTTP_400_BAD_REQUEST)
    try:
        # ✅ 校验会话是否属于当前用户， user=request.user
        session = ChatSession.objects.get(id=session_id, user=request.user)
    except ChatSession.DoesNotExist:
        return Response({'detail': '会话不存在或无权限'}, status=status.HTTP_404_NOT_FOUND)

    messages = ChatMessage.objects.filter(session=session).order_by('created_at')
    return Response(ChatMessageSerializer(messages, many=True).data)

