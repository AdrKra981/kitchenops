<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    /**
     * Run the migrations.
     */
    public function up(): void
    {
        Schema::table('users', function (Blueprint $table) {
            $table->unique(['tenant_id', 'id']);
        });

        Schema::create('purchase_orders', function (Blueprint $table) {
            $table->uuid('id')->primary()->default(DB::raw('gen_random_uuid()'));
            $table->foreignUuid('tenant_id')
                ->default(DB::raw('current_tenant_id()'))
                ->constrained();
            $table->uuid('restaurant_id');
            $table->uuid('supplier_id');
            $table->string('status')->default('pending_approval');
            $table->char('currency', 3);
            $table->text('agent_thread_id')->nullable();
            $table->uuid('decided_by')->nullable();
            $table->timestampTz('decided_at')->nullable();
            $table->timestampTz('sent_at')->nullable();
            $table->timestampTz('created_at')->useCurrent();
            $table->timestampTz('updated_at')->useCurrent();

            $table->foreign(['tenant_id', 'restaurant_id'])->references(['tenant_id', 'id'])->on('restaurants');
            $table->foreign(['tenant_id', 'supplier_id'])->references(['tenant_id', 'id'])->on('suppliers');
            $table->foreign(['tenant_id', 'decided_by'])->references(['tenant_id', 'id'])->on('users');
            $table->unique(['tenant_id', 'id']);
            $table->unique(['tenant_id', 'agent_thread_id', 'supplier_id']);
        });

        DB::statement(<<<'SQL'
            ALTER TABLE purchase_orders
                ADD CONSTRAINT purchase_orders_currency_check CHECK (currency ~ '^[A-Z]{3}$'),
                ADD CONSTRAINT purchase_orders_status_check CHECK (status IN ('pending_approval', 'approved', 'rejected', 'sent')),
                ADD CONSTRAINT purchase_orders_decision_check CHECK (
                    (status = 'pending_approval' AND decided_by IS NULL AND decided_at IS NULL AND sent_at IS NULL)
                    OR (status IN ('approved', 'rejected') AND decided_by IS NOT NULL AND decided_at IS NOT NULL AND sent_at IS NULL)
                    OR (status = 'sent' AND decided_by IS NOT NULL AND decided_at IS NOT NULL AND sent_at IS NOT NULL)
                );
        SQL);

        DB::statement(<<<'SQL'
            CREATE POLICY tenant_isolation_for_purchase_orders ON purchase_orders
                USING (tenant_id = current_tenant_id())
                WITH CHECK (tenant_id = current_tenant_id());
        SQL);
        DB::statement('ALTER TABLE purchase_orders ENABLE ROW LEVEL SECURITY');
        DB::statement('ALTER TABLE purchase_orders FORCE ROW LEVEL SECURITY');
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        Schema::dropIfExists('purchase_orders');
        Schema::table('users', function (Blueprint $table) {
            $table->dropUnique(['tenant_id', 'id']);
        });
    }
};
