from django.db.models import Prefetch
from rest_framework import permissions, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import Material, MaterialColorInventory
from .serializers import (
    MaterialSerializer,
    PrintOrderCreateSerializer,
    PrintOrderSerializer,
    QuoteRequestSerializer,
)


class MaterialListAPIView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "public_materials"

    def get(self, request):
        queryset = Material.objects.filter(is_active=True).prefetch_related(
            Prefetch(
                "color_inventories",
                queryset=MaterialColorInventory.objects.filter(is_active=True).order_by("color"),
                to_attr="active_colors",
            )
        )
        return Response(MaterialSerializer(queryset, many=True).data)


class QuoteCalculateAPIView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "public_quote"

    def post(self, request):
        serializer = QuoteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        quote = serializer.quote()
        return Response(quote)


class PrintOrderCreateAPIView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "public_order"

    def post(self, request):
        serializer = PrintOrderCreateSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        order = serializer.save()
        return Response(
            PrintOrderSerializer(order, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )
