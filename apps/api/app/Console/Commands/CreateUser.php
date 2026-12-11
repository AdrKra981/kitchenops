<?php

namespace App\Console\Commands;

use Illuminate\Console\Command;
use Illuminate\Database\UniqueConstraintViolationException;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Hash;
use Illuminate\Support\Facades\Validator;
use Illuminate\Support\Str;

class CreateUser extends Command
{
    protected $signature = 'kitchenops:create-user
        {email : Login email}
        {--tenant= : UUID of an existing tenant}
        {--name= : Display name (defaults to the part of the email before @)}';

    protected $description = 'Create a panel user in an existing tenant; the password is asked interactively';

    public function handle(): int
    {
        $email = strtolower((string) $this->argument('email'));
        $tenantId = strtolower((string) $this->option('tenant'));
        $validator = Validator::make(
            ['email' => $email, 'tenant' => $tenantId],
            ['email' => ['required', 'email', 'max:255'], 'tenant' => ['required', 'uuid']],
        );
        if ($validator->fails()) {
            foreach ($validator->errors()->all() as $message) {
                $this->error($message);
            }

            return self::INVALID;
        }

        // Asked interactively so the password never lands in shell history.
        $password = (string) $this->secret('Password (at least 12 characters)');
        if (mb_strlen($password) < 12) {
            $this->error('The password must have at least 12 characters.');

            return self::INVALID;
        }
        if ($password !== (string) $this->secret('Repeat password')) {
            $this->error('The passwords do not match.');

            return self::INVALID;
        }

        $name = (string) ($this->option('name') ?: Str::before($email, '@'));

        try {
            $created = DB::transaction(function () use ($email, $tenantId, $name, $password): ?array {
                DB::select("SELECT set_config('app.tenant_id', ?, true)", [$tenantId]);
                $tenantName = DB::table('tenants')->where('id', $tenantId)->value('name');
                if ($tenantName === null) {
                    return null;
                }

                $id = (string) Str::uuid();
                DB::table('users')->insert([
                    'id' => $id,
                    'tenant_id' => $tenantId,
                    'name' => $name,
                    'email' => $email,
                    'password' => Hash::make($password),
                ]);

                return [$id, $tenantName];
            });
        } catch (UniqueConstraintViolationException) {
            $this->error('A user with this email already exists.');

            return self::FAILURE;
        }

        if ($created === null) {
            $this->error("Tenant {$tenantId} does not exist.");

            return self::FAILURE;
        }

        [$id, $tenantName] = $created;
        $this->info("Created {$email} ({$id}) in {$tenantName}.");

        return self::SUCCESS;
    }
}
