
from .models import Repository, ConstraintChangeApproval
from rest_framework import serializers
from .models import Repository


class RepositorySerializer(serializers.ModelSerializer):

    class Meta:
        model = Repository
        fields = "__all__"
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]
        
class ConstraintChangeProposalSerializer(serializers.Serializer):
    package = serializers.CharField()
    version = serializers.CharField()
    current_constraint = serializers.CharField(
        source="proposal.current_constraint",
        allow_null=True,
    )
    proposed_constraint = serializers.CharField(
        source="proposal.proposed_constraint",
    )
    requires_approval = serializers.BooleanField(
        source="proposal.requires_approval",
    )
    approved = serializers.BooleanField(
        source="proposal.approved",
    )
    
class ConstraintChangeApprovalSerializer(serializers.ModelSerializer):

    class Meta:
        model = ConstraintChangeApproval
        fields = [
            "id",
            "repository",
            "package_name",
            "current_constraint",
            "proposed_constraint",
            "proposed_version",
            "status",
            "reviewed_by",
            "review_comment",
            "reviewed_at",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "reviewed_at",
            "created_at",
        ]